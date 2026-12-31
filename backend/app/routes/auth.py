from datetime import timedelta
from secrets import token_urlsafe

from fastapi import APIRouter
from sqlalchemy import delete, select

from ..config import settings
from ..db import now
from ..errors import Problem
from ..models import Audit, Login, User
from ..schemas import Credentials, PasswordChange, Retention
from ..services.auth import DB, Auth, digest, hasher, matches
from ..services.throttle import begin_attempt, record_failure, record_success

router = APIRouter(prefix="/auth")
dummy = hasher.hash(token_urlsafe(32))


def profile(user):
    return dict(id=user.id, username=user.username, retention_days=user.retention_days)


@router.post("/login")
def login(body: Credentials, db: DB):
    username = body.username.lower()
    window, key = begin_attempt(db, username)
    user = db.scalar(select(User).where(User.username == username).with_for_update())
    if (
        not matches(
            user.password_hash if user else dummy, body.password.get_secret_value()
        )
        or not user
    ):
        record_failure(window, key)
        db.commit()  # Persist failed attempts even though the request returns 401.
        raise Problem(401, "credentials", "Incorrect username or password.")
    record_success(window, key)
    token = token_urlsafe(32)
    expiry = now() + timedelta(minutes=settings.login_minutes)
    db.add(Login(user_id=user.id, token_hash=digest(token), expires_at=expiry))
    db.add(Audit(actor_id=user.id, event="login"))
    db.commit()
    return dict(token=token, expires_at=expiry, account=profile(user))


@router.post("/recording-window")
def recording_window(auth: Auth, db: DB):
    """Reserve time for a consented capture; no password or refresh credential is stored.

    A bearer token cannot be extended beyond 24 hours from its original login.
    Existing sign-out/password revocation still removes the same login row.
    """
    entry = db.scalar(
        select(Login)
        .where(Login.id == auth.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    stamp = now()
    if not entry or entry.expires_at <= stamp:
        raise Problem(401, "authentication", "Sign in again before recording.")
    required = stamp + timedelta(minutes=65)
    if entry.created_at + timedelta(hours=24) < required:
        raise Problem(
            409,
            "renew_login",
            "Your sign-in is too old for a full recording. Sign out and sign in again.",
        )
    if entry.expires_at < required:
        entry.expires_at = required
        db.add(Audit(actor_id=entry.user_id, event="recording_window"))
    result = dict(expires_at=entry.expires_at, account=profile(entry.user))
    db.commit()
    return result


@router.get("/me")
def me(auth: Auth):
    return profile(auth.user)


@router.patch("/me")
def update(body: Retention, auth: Auth, db: DB):
    auth.user.retention_days = body.retention_days
    db.add(Audit(actor_id=auth.user_id, event="retention_changed"))
    db.commit()
    return profile(auth.user)


@router.post("/password")
def password(body: PasswordChange, auth: Auth, db: DB):
    user = db.get(User, auth.user_id, with_for_update=True)
    if not matches(user.password_hash, body.current.get_secret_value()):
        raise Problem(403, "password", "Check your current password.")
    user.password_hash = hasher.hash(body.password.get_secret_value())
    db.execute(delete(Login).where(Login.user_id == user.id, Login.id != auth.id))
    db.add(Audit(actor_id=user.id, event="password_changed"))
    db.commit()
    return dict(updated=True)


@router.post("/logout")
def logout(auth: Auth, db: DB):
    db.add(Audit(actor_id=auth.user_id, event="logout"))
    db.delete(auth)
    db.commit()
    return dict(signed_out=True)

import logging
import time
from datetime import timedelta
from hashlib import sha256
from uuid import UUID

from sqlalchemy import BigInteger, cast, delete, func, select
from sqlalchemy.dialects.postgresql import insert

from ..config import settings
from ..db import Database, now
from ..models import (
    Audit,
    Export,
    Login,
    LoginThrottle,
    Media,
    Session,
    SessionRequestFence,
)

log = logging.getLogger("mozhipin.retention")


def unlink_private(path):
    try:
        path.unlink(missing_ok=True)
    except OSError:
        # Keep the orphan eligible for the next sweep; never log private paths.
        log.error("Private file cleanup failed; retry pending")
        return False
    return True


def media_path(key):
    return settings.media / f"{key}.media"


def visible():
    return (Session.retention_until > now()) & (
        (Session.state != "pending")
        | (Session.created_at > now() - timedelta(hours=24))
    )


def lock_request(db, owner, request_id):
    # Lock by the opaque idempotency key before acquiring any session row lock.
    # Serializes a late intake retry against deletion in every API process.
    key = sha256(f"mozhipin-intake:{owner}:{request_id}".encode()).hexdigest()
    lock_id = int.from_bytes(bytes.fromhex(key[:16]), "big", signed=True)
    db.execute(select(func.pg_advisory_xact_lock(cast(lock_id, BigInteger))))
    return key


def retired_request(db, key):
    return (
        db.scalar(
            select(SessionRequestFence.key).where(
                SessionRequestFence.key == key, SessionRequestFence.expires_at > now()
            )
        )
        is not None
    )


def purge(db, item, event, key):
    path = media_path(item.media.storage_key) if item.media else None
    db.add(Audit(actor_id=item.owner_id, event=event))
    # Keep only an opaque hash of the owner/request key for the 24-hour
    # recovery window; no title, transcript, media key or original UUID.
    expires = now() + timedelta(hours=24)
    db.execute(
        insert(SessionRequestFence)
        .values(key=key, expires_at=expires)
        .on_conflict_do_update(index_elements=["key"], set_={"expires_at": expires})
    )
    db.delete(item)
    db.commit()
    if path:
        unlink_private(path)


def sweep():
    """Called at startup and periodically. Reconcile leftovers after interrupted commits."""
    with Database() as db:
        db.execute(delete(Login).where(Login.expires_at <= now()))
        db.execute(delete(Export).where(Export.expires_at <= now()))
        db.execute(delete(LoginThrottle).where(LoginThrottle.expires_at <= now()))
        db.execute(
            delete(SessionRequestFence).where(SessionRequestFence.expires_at <= now())
        )
        db.commit()
        # Acquire request locks before session locks (same order as DELETE).
        # Recheck expiry under the session lock; retention may have changed.
        expired = list(
            db.execute(
                select(Session.id, Session.owner_id, Session.request_id).where(
                    ~visible()
                )
            )
        )
        db.commit()
        for sid, owner, request_id in expired:
            key = lock_request(db, owner, request_id)
            item = db.scalar(
                select(Session)
                .where(Session.id == sid, ~visible())
                .with_for_update(skip_locked=True)
            )
            if item:
                purge(db, item, "expired", key)
            else:
                db.rollback()
        cutoff = time.time() - 3600
        for path in settings.media.iterdir():
            if path.suffix not in (".part", ".media"):
                continue
            try:
                key = UUID(path.stem)
                if str(key) != path.stem or path.stat().st_mtime > cutoff:
                    continue
            except (ValueError, FileNotFoundError):
                continue
            if path.suffix == ".part" or not db.scalar(
                select(Media.id).where(Media.storage_key == key)
            ):
                unlink_private(path)

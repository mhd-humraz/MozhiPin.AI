"""Serialize login verification and bound failures across API processes/restarts.

MozhiPin is a single-machine service: the global cap also limits attempts using
rotating unknown usernames. No raw username, password or IP is stored here.
"""

from datetime import timedelta

from sqlalchemy.dialects.postgresql import insert

from ..db import now
from ..errors import Problem
from ..models import LoginThrottle
from .auth import digest

WINDOW = timedelta(minutes=5)
ACCOUNT_LIMIT = 5
GLOBAL_LIMIT = 30


def begin_attempt(db, username):
    # An upsert both creates the singleton and locks it until commit/rollback.
    # This prevents concurrent attempts from bypassing the limit, and bounds
    # simultaneous expensive Argon2 verification on the local reference host.
    stmt = insert(LoginThrottle).values(
        id=1, expires_at=now() + WINDOW, failures=0, accounts={}
    )
    window = db.scalar(
        stmt.on_conflict_do_update(index_elements=["id"], set_={"id": 1}).returning(
            LoginThrottle
        )
    )
    if window.expires_at <= now():
        window.expires_at = now() + WINDOW
        window.failures = 0
        window.accounts = {}
    key = digest(username.lower())
    if window.failures >= GLOBAL_LIMIT or window.accounts.get(key, 0) >= ACCOUNT_LIMIT:
        raise Problem(
            429,
            "login_throttled",
            "Too many sign-in attempts. Wait up to five minutes and try again.",
        )
    return window, key


def record_failure(window, key):
    window.failures += 1
    window.accounts = {**window.accounts, key: window.accounts.get(key, 0) + 1}


def record_success(window, key):
    window.accounts = {k: v for k, v in window.accounts.items() if k != key}

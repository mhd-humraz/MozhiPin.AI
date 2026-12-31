"""Single active inference slot for all workers of this database/reference host."""

from contextlib import contextmanager
import fcntl
import os

from sqlalchemy import text

from ..config import settings
from ..db import engine

# The host-level lock also survives a temporary loss of the DB connection.
# The DB-level lock coordinates accidental additional workers on other hosts.
LOCK = 0x4D4F5A484950494E


@contextmanager
def inference_slot():
    settings.media.mkdir(mode=0o700, parents=True, exist_ok=True)
    # A persistent empty file, outside the media directory so media purging
    # cannot remove its inode while a worker holds the lock.
    path = settings.media.parent / ("." + settings.media.name + ".inference.lock")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        with engine.connect() as conn:
            acquired = conn.scalar(
                text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK}
            )
            conn.commit()
            try:
                yield acquired
            finally:
                if acquired:
                    try:
                        conn.execute(
                            text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK}
                        )
                        conn.commit()
                    except Exception:
                        # Never return a connection potentially holding a lock
                        # to the pool. The backend releases it on disconnect.
                        conn.invalidate()
    finally:
        os.close(fd)

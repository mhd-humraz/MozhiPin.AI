import logging
import time
from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, select

from ..config import settings
from ..db import Database, now
from ..models import Audit, Login, Media, Session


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


def purge(db, item, event):
    path = media_path(item.media.storage_key) if item.media else None
    db.add(Audit(actor_id=item.owner_id, event=event))
    db.delete(item)
    db.commit()
    if path:
        unlink_private(path)


def sweep():
    """Called at startup and periodically. Reconcile leftovers after interrupted commits."""
    with Database() as db:
        db.execute(delete(Login).where(Login.expires_at <= now()))
        db.commit()
        while item := db.scalar(
            select(Session).where(~visible()).with_for_update(skip_locked=True).limit(1)
        ):
            purge(db, item, "expired")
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

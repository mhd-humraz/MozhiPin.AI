import asyncio
import hashlib
import os
from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, Query, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload

from ..config import settings
from ..db import now
from ..errors import Problem, missing
from ..models import Audit, Consent, Login, Media, Session
from ..schemas import Intake, Mode, Retention
from ..services.auth import DB, Auth, digest
from ..services.media import check_size, inspect_media
from ..services.private_response import PrivateFileResponse, access_guard
from ..services.storage import lock_request, media_path, purge, retired_request, visible

router = APIRouter(prefix="/sessions")


def owned(db, actor, sid, lock=False):
    query = select(Session).where(
        Session.id == sid, Session.owner_id == actor, visible()
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    item = db.scalar(query)
    if not item:
        raise missing()
    return item


def view(item):
    media = item.media
    return dict(
        id=item.id,
        title=item.title,
        mode=item.mode,
        language=item.language,
        recorded_at=item.recorded_at,
        time_zone=item.time_zone,
        created_at=item.created_at,
        retention_until=item.retention_until,
        state=item.state,
        source="tab" if item.source_host else "import",
        source_host=item.source_host,
        interrupted=item.interrupted,
        media=(
            dict(
                id=media.id,
                format=media.format,
                duration_ms=media.duration_ms,
                size_bytes=media.size_bytes,
                codec=media.codec,
                channels=media.channels,
                sample_rate=media.sample_rate,
                validated=media.validated,
            )
            if media
            else None
        ),
    )


@router.post("", status_code=201)
def create(body: Intake, auth: Auth, db: DB, idempotency_key: UUID = Header()):
    key = lock_request(db, auth.user_id, idempotency_key)
    if retired_request(db, key):
        raise Problem(
            410, "deleted", "This recording was deleted. Start a new recording instead."
        )
    fingerprint = digest(body.model_dump_json())
    created = now()
    values = body.model_dump(
        exclude={
            "consent",
            "notice_version",
            "retention_days",
            "source",
            "confirmed_at",
        }
    )
    if body.confirmed_at and not created - timedelta(
        hours=25
    ) <= body.confirmed_at <= created + timedelta(minutes=5):
        raise Problem(
            422, "consent", "Recording permission is outside the recovery period."
        )
    statement = insert(Session).values(
        **values,
        owner_id=auth.user_id,
        request_id=idempotency_key,
        request_hash=fingerprint,
        created_at=created,
        retention_until=created
        + timedelta(days=body.retention_days or auth.user.retention_days),
    )
    sid = db.scalar(
        statement.on_conflict_do_nothing(
            index_elements=["owner_id", "request_id"]
        ).returning(Session.id)
    )
    if sid:
        db.add(
            Consent(
                session_id=sid,
                actor_id=auth.user_id,
                notice_version=body.notice_version,
                source=body.source,
                created_at=body.confirmed_at or created,
            )
        )
        db.add(Audit(actor_id=auth.user_id, session_id=sid, event="consent"))
    else:
        item = db.scalar(
            select(Session).where(
                Session.request_id == idempotency_key,
                Session.owner_id == auth.user_id,
                visible(),
            )
        )
        if not item or item.request_hash != fingerprint:
            raise Problem(
                409, "conflict", "Import details changed. Start a new import."
            )
        sid = item.id
    db.commit()
    return dict(id=sid)


@router.get("")
def history(
    auth: Auth,
    db: DB,
    q: str = Query("", max_length=160),
    mode: Mode | None = None,
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    query = (
        select(Session)
        .where(Session.owner_id == auth.user_id, visible())
        .options(selectinload(Session.media))
    )
    if q:
        query = query.where(Session.title.icontains(q, autoescape=True))
    if mode:
        query = query.where(Session.mode == mode)
    query = query.order_by(Session.created_at.desc(), Session.id.desc())
    if limit is not None:
        query = query.offset(offset).limit(limit)
    elif offset:
        query = query.offset(offset)
    rows = [view(row) for row in db.scalars(query)]
    db.add(Audit(actor_id=auth.user_id, event="list"))
    db.commit()
    return rows


@router.get("/stats")
def stats(auth: Auth, db: DB):
    total, duration, academic, meeting = db.execute(
        select(
            func.count(Media.id),
            func.coalesce(func.sum(Media.duration_ms), 0),
            func.count(Media.id).filter(Session.mode == "academic"),
            func.count(Media.id).filter(Session.mode == "meeting"),
        )
        .join(Session, Session.id == Media.session_id)
        .where(Session.owner_id == auth.user_id, visible(), Media.validated)
    ).one()
    return dict(
        recordings=total, duration_ms=duration, academic=academic, meetings=meeting
    )


@router.get("/{sid}")
def details(sid: UUID, auth: Auth, db: DB):
    item = owned(db, auth.user_id, sid)
    result = view(item)
    result.update(
        consented_at=item.consent.created_at, notice_version=item.consent.notice_version
    )
    db.add(Audit(actor_id=auth.user_id, session_id=sid, event="details"))
    db.commit()
    return result


def finalize(db, actor, login_id, sid, temp, key, sha, size, extension, metadata):
    # Recheck ownership and revocation after slow uploads. Serialize competing writers.
    item = owned(db, actor, sid, True)
    if not db.scalar(
        select(Login.id).where(Login.id == login_id, Login.expires_at > now())
    ):
        raise Problem(401, "authentication", "Sign in to continue.")
    if not item.consent:
        raise Problem(422, "consent", "Confirm permission before uploading.")
    if item.media:
        if item.media.sha256 != sha or item.media.format != extension:
            raise Problem(409, "conflict", "A different recording is already stored.")
        return view(item)
    path = media_path(key)
    os.replace(temp, path)
    item.media = Media(storage_key=key, sha256=sha, size_bytes=size, **metadata)
    item.state = "incomplete" if item.interrupted else "imported"
    db.add(Audit(actor_id=actor, session_id=sid, event="import"))
    db.commit()
    return view(item)


@router.put("/{sid}/media")
async def upload(
    sid: UUID,
    request: Request,
    auth: Auth,
    db: DB,
    format: str = Query(pattern="^(mp3|wav|m4a|webm|mp4)$"),
):
    actor, login_id = auth.user_id, auth.id
    item = await run_in_threadpool(owned, db, actor, sid)
    if not await run_in_threadpool(lambda: item.consent):
        raise Problem(422, "consent", "Confirm permission before uploading.")
    await run_in_threadpool(db.commit)
    if "content-length" in request.headers:
        declared = request.headers["content-length"]
        if not declared.isascii() or not declared.isdecimal():
            raise Problem(422, "invalid_length", "Invalid upload content length.")
        try:
            declared_size = int(declared)
        except ValueError:
            raise Problem(422, "invalid_length", "Invalid upload content length.")
        check_size(declared_size)
    key = uuid4()
    temp = settings.media / f"{key}.part"
    size = 0
    sha = hashlib.sha256()
    try:
        async with asyncio.timeout(900):
            with temp.open("xb") as dest:
                os.chmod(temp, 0o600)
                async for chunk in request.stream():
                    size += len(chunk)
                    check_size(size)
                    sha.update(chunk)
                    await run_in_threadpool(dest.write, chunk)
        metadata = await run_in_threadpool(inspect_media, temp, format)
        return await run_in_threadpool(
            finalize,
            db,
            actor,
            login_id,
            sid,
            temp,
            key,
            sha.hexdigest(),
            size,
            format,
            metadata,
        )
    except TimeoutError:
        raise Problem(408, "timeout", "Upload timed out. Try again.")
    finally:
        temp.unlink(missing_ok=True)


@router.get("/{sid}/media")
def source(sid: UUID, auth: Auth, db: DB):
    item = owned(db, auth.user_id, sid)
    if not item.media:
        raise missing()
    path = media_path(item.media.storage_key)
    if not path.is_file():
        raise missing()
    db.add(Audit(actor_id=auth.user_id, session_id=sid, event="source_read"))
    db.commit()
    return PrivateFileResponse(
        path,
        guard=access_guard(auth.user_id, auth.id, sid),
        media_type="application/octet-stream",
        filename=f"source.{item.media.format}",
    )


@router.patch("/{sid}")
def retention(sid: UUID, body: Retention, auth: Auth, db: DB):
    item = owned(db, auth.user_id, sid, True)
    expires = item.created_at + timedelta(days=body.retention_days)
    if expires <= now():
        raise Problem(
            422,
            "expired",
            "That date has passed. Choose more days or delete the session.",
        )
    item.retention_until = expires
    db.add(Audit(actor_id=auth.user_id, session_id=sid, event="retention_changed"))
    db.commit()
    return view(item)


@router.delete("/{sid}")
def remove(sid: UUID, auth: Auth, db: DB):
    item = owned(db, auth.user_id, sid)
    key = lock_request(db, auth.user_id, item.request_id)
    item = owned(db, auth.user_id, sid, True)
    purge(db, item, "deleted", key)
    return dict(id=sid, deleted_at=now())

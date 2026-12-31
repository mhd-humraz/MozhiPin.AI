import asyncio
import json
from uuid import UUID

from fastapi import APIRouter, Header
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from ..db import Database, now
from ..errors import Problem, missing
from ..models import Audit, Job, Login, Session
from ..services.audio import DecodeFailure, decode, wav_chunks
from ..services.auth import DB, Auth
from ..services.queue import end_runs, enqueue
from ..services.private_response import PrivateStreamResponse, access_guard
from ..services.storage import visible
from .sessions import owned

router = APIRouter()
TERMINAL = {"cancelled", "completed", "failed"}


def status(job):
    return dict(
        id=str(job.id),
        session_id=str(job.session_id),
        state=job.state,
        stage=job.stage,
        progress=job.progress,
        attempt=job.attempt,
        error=job.error,
    )


def authorized(db, owner, jid):
    job = db.scalar(
        select(Job)
        .join(Session)
        .where(Job.id == jid, Session.owner_id == owner, visible())
    )
    if not job:
        raise missing()
    return job


@router.get("/sessions/{sid}/audio")
def audio(sid: UUID, auth: Auth, db: DB):
    item = owned(db, auth.user_id, sid)
    if not item.media:
        raise missing()
    media = item.media
    guard = access_guard(auth.user_id, auth.id, sid)
    db.add(Audit(actor_id=auth.user_id, session_id=item.id, event="playback"))
    db.commit()
    try:
        file, n = decode(media, check=guard)
    except DecodeFailure:
        raise Problem(422, "decode", "Playback unavailable. Check the source file.")
    return PrivateStreamResponse(
        wav_chunks(file, n),
        guard=guard,
        cleanup=file.close,
        media_type="audio/wav",
        headers={"Content-Length": str(n + 44)},
    )


@router.post("/sessions/{sid}/process", status_code=202)
def process(sid: UUID, auth: Auth, db: DB, idempotency_key: UUID = Header()):
    item = owned(db, auth.user_id, sid, True)
    if not item.consent or not item.media or not item.media.validated:
        raise Problem(422, "source", "Finish the validated upload before processing.")
    job = db.scalar(select(Job).where(Job.session_id == sid))
    if not job:
        job = Job(session_id=sid, request_id=idempotency_key)
        enqueue(job, item)
        db.add(job)
        db.add(Audit(actor_id=auth.user_id, session_id=sid, event="process"))
        db.commit()
    return status(job)


@router.get("/sessions/{sid}/job")
def latest(sid: UUID, auth: Auth, db: DB):
    owned(db, auth.user_id, sid)
    job = db.scalar(select(Job).where(Job.session_id == sid))
    return status(job) if job else None


@router.get("/jobs/{jid}")
def job_status(jid: UUID, auth: Auth, db: DB):
    return status(authorized(db, auth.user_id, jid))


@router.post("/jobs/{jid}/{action}")
def control(jid: UUID, action: str, auth: Auth, db: DB):
    sid = authorized(db, auth.user_id, jid).session_id
    item = owned(db, auth.user_id, sid, True)
    job = db.get(Job, jid, with_for_update=True, populate_existing=True)
    if action == "cancel" and job.state in {"queued", "running"}:
        job.lease = None
        job.state = job.stage = "cancelled"
        job.checkpoint = {}
        job.progress = 0
        item.state = "incomplete" if item.interrupted else "imported"
        end_runs(db, jid, "cancelled")
    elif action == "retry" and job.state in {"failed", "cancelled"}:
        enqueue(job, item)
    else:
        raise Problem(
            409, "job", "This operation is unavailable. Refresh the job status."
        )
    db.add(Audit(actor_id=auth.user_id, session_id=sid, event=action))
    db.commit()
    return status(job)


def poll(jid, login_id):
    with Database() as db:
        login = db.get(Login, login_id)
        if not login or login.expires_at <= now():
            return None
        try:
            return status(authorized(db, login.user_id, jid))
        except Problem:
            return None


@router.get("/jobs/{jid}/events")
def events(jid: UUID, auth: Auth, db: DB):
    authorized(db, auth.user_id, jid)
    login_id = auth.id
    db.commit()

    async def stream():
        while True:
            value = await asyncio.to_thread(poll, jid, login_id)
            if not value:
                break
            yield "data: " + json.dumps(value) + "\n\n"
            if value["state"] in TERMINAL:
                break
            await asyncio.sleep(1)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )

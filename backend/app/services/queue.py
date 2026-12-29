"""The database is the durable queue. Redis messages are repeatable delivery hints."""

from datetime import timedelta
from uuid import uuid4

from celery import Celery
from sqlalchemy import select, update

from ..config import settings
from ..db import Database, now
from ..models import Job, ModelRun, Session
from .storage import visible

celery = Celery("mozhipin", broker=settings.broker or "memory://")
celery.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_timeout=2,
    broker_transport_options={
        "socket_connect_timeout": 2,
        "socket_timeout": 2,
        "visibility_timeout": 300,
    },
    task_default_queue="mozhipin.transcription",
    broker_connection_retry_on_startup=True,
)


def locked(db, jid):
    sid = db.scalar(select(Job.session_id).where(Job.id == jid))
    if not sid:
        return None, None
    item = db.scalar(
        select(Session).where(Session.id == sid, visible()).with_for_update()
    )
    if not item:
        return None, None
    job = db.scalar(
        select(Job)
        .where(Job.id == jid)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return item, job


def end_runs(db, jid, status):
    db.execute(
        update(ModelRun)
        .where(ModelRun.job_id == jid, ModelRun.status == "running")
        .values(status=status, finished_at=now())
    )


def enqueue(job, item):
    job.stage = "waiting"
    job.state = item.state = "queued"
    job.lease = None
    job.due = now()
    job.error = None


def dispatch():
    """Reissue lost deliveries and fence expired workers with a new lease."""
    with Database() as db:
        ids = list(
            db.scalars(
                select(Job.id)
                .join(Session)
                .where(
                    visible(), Job.state.in_(["queued", "running"]), Job.due <= now()
                )
                .order_by(Job.due)
                .limit(20)
            )
        )
    for jid in ids:
        with Database.begin() as db:
            item, job = locked(db, jid)
            if not job or job.state not in ("queued", "running") or job.due > now():
                continue
            if job.state == "running":
                end_runs(db, jid, "interrupted")
                if job.attempt >= 3:
                    job.state = item.state = "failed"
                    job.stage = "interrupted"
                    job.error = "The worker stopped repeatedly. Check memory and restart the worker before retrying."
                    job.lease = None
                    continue
                enqueue(job, item)
            job.due = now() + timedelta(seconds=60)
        celery.send_task(
            "mozhipin.transcribe", args=[str(jid)], retry=False, expires=120
        )


def claim(jid):
    with Database.begin() as db:
        item, job = locked(db, jid)
        if not job or job.state != "queued" or not item.media or not item.consent:
            return
        job.state = item.state = "running"
        job.lease = uuid4()
        job.attempt += 1
        job.due = now() + timedelta(seconds=120)
        job.stage = "decoding"
        job.progress = max(job.progress, 3)
        db.add(
            ModelRun(
                job_id=job.id,
                session_id=item.id,
                stage="asr",
                model_version=settings.whisper_model,
                parameters={
                    "language": item.language,
                    "device": settings.whisper_device,
                    "vocabulary": bool(settings.whisper_hotwords),
                },
                started_at=now(),
                status="running",
                attempt=job.attempt,
            )
        )
        return job.lease, item.media, item.language, job.checkpoint

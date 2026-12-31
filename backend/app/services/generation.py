"""Durable draft jobs. Only an atomic, successful publication supersedes a review."""

import gc
import logging
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select, update

from ..config import settings
from ..db import Database, now
from ..models import (
    ActionItem,
    Audit,
    Draft,
    Evidence,
    Job,
    ModelRun,
    Output,
    Revision,
    Segment,
    Session,
    TaskEvent,
)
from .drafting import batches, compose
from .ollama import GenerationError, Ollama
from .queue import celery
from .inference_slot import inference_slot
from .storage import visible


def invalidate(db, rid):
    db.execute(
        update(Draft)
        .where(
            Draft.revision_id == rid, Draft.state.in_(["queued", "running", "ready"])
        )
        .values(state="stale", lease=None)
    )
    db.execute(
        update(Output)
        .where(Output.revision_id == rid, Output.approval != "rejected")
        .values(approval="stale")
    )
    db.execute(
        update(ModelRun)
        .where(ModelRun.input_revision == rid, ModelRun.status == "running")
        .values(status="stale", finished_at=now())
    )


def new_draft(db, rid, key, manual=False):
    number = (
        db.scalar(select(func.max(Draft.edition)).where(Draft.revision_id == rid)) or 0
    )
    draft = Draft(
        revision_id=rid,
        request_id=key,
        edition=number + 1,
        state="ready" if manual else "queued",
        model="manual" if manual else settings.ollama_model,
        parameters={"context": settings.ollama_context, "pipeline": 1},
    )
    db.add(draft)
    db.flush()
    return draft


def add_claim(db, item, draft, claim, manual=False):
    sources = claim.sources
    if not sources or any(
        s.revision_id != draft.revision_id
        or not s.text.strip()
        or not 0 <= s.start_ms < s.end_ms <= item.media.duration_ms
        for s in sources
    ):
        raise GenerationError("A source does not match the selected revision.")
    meta = dict(
        ids=[str(s.id) for s in sources],
        start_ms=min(s.start_ms for s in sources),
        end_ms=max(s.end_ms for s in sources),
        question=claim.question,
        manual=manual,
    )
    output = Output(
        revision_id=draft.revision_id,
        kind=claim.kind,
        body=claim.content,
        version=draft.edition,
        draft_id=draft.id,
        approval="pending",
        validation="uncertain" if any(s.uncertain for s in sources) else "linked",
        details=meta,
    )
    db.add(output)
    db.flush()
    for s in sources:
        db.add(
            Evidence(
                revision_id=draft.revision_id, output_id=output.id, segment_id=s.id
            )
        )
    if claim.task:
        task = ActionItem(output_id=output.id, progress="open", **claim.task)
        db.add(task)
        db.flush()
        db.add(
            TaskEvent(
                task_id=task.id,
                actor_id=item.owner_id,
                next_state="pending",
                changes={
                    "action": "created",
                    "fields": {
                        k: str(v) if v is not None else None
                        for k, v in claim.task.items()
                    },
                },
            )
        )


def locked(db, did):
    item = db.scalar(
        select(Session)
        .join(Revision)
        .join(Draft)
        .where(Draft.id == did, visible())
        .with_for_update(of=Session)
    )
    if not item:
        return None, None
    return item, db.get(Draft, did, with_for_update=True)


def end_run(db, d, status):
    db.execute(
        update(ModelRun)
        .where(
            ModelRun.input_revision == d.revision_id,
            ModelRun.status == "running",
            ModelRun.stage == "draft",
        )
        .values(
            status=status,
            finished_at=now(),
            model_version=d.model,
            parameters=d.parameters,
        )
    )


def dispatch_drafts():
    with Database() as db:
        ids = list(
            db.scalars(
                select(Draft.id)
                .where(Draft.state.in_(["queued", "running"]), Draft.due <= now())
                .order_by(Draft.due)
                .limit(12)
            )
        )
    for did in ids:
        with Database.begin() as db:
            item, d = locked(db, did)
            if not d or d.state not in ("queued", "running") or d.due > now():
                continue
            if d.state == "running":
                end_run(db, d, "interrupted")
                d.lease = None
                if d.attempt >= 2:
                    d.state = "failed"
                    d.finished_at = now()
                    d.error = "Draft interrupted twice. Check worker memory or review manually."
                    continue
                d.state = "queued"
            d.due = now() + timedelta(seconds=60)
        celery.send_task("mozhipin.generate", args=[str(did)], retry=False, expires=120)


def expiry():
    return now() + timedelta(
        seconds=(settings.ollama_timeout + 10) * (settings.ollama_retries + 1) * 2 + 60
    )


@celery.task(name="mozhipin.generate")
def generate(identifier):
    with inference_slot() as acquired:
        if acquired:
            return generate_one(identifier)


def generate_one(identifier):
    from .speech import load_model

    did = UUID(identifier)
    lease = uuid4()
    with Database.begin() as db:
        item, d = locked(db, did)
        if not d or d.state != "queued" or not item.consent or not item.media:
            return
        d.lease = lease
        d.attempt += 1
        d.state = "running"
        d.due = expiry()
        rows = list(
            db.scalars(
                select(Segment)
                .where(Segment.revision_id == d.revision_id)
                .order_by(Segment.position)
            )
        )
        job_id = db.scalar(select(Job.id).where(Job.session_id == item.id))
        if job_id:
            db.add(
                ModelRun(
                    job_id=job_id,
                    session_id=item.id,
                    input_revision=d.revision_id,
                    stage="draft",
                    model_version=d.model,
                    parameters=d.parameters,
                    started_at=now(),
                    attempt=d.attempt,
                    status="running",
                )
            )
    model = None
    error = None
    try:
        load_model.cache_clear()
        gc.collect()
        model = Ollama()
        if model.model != d.model or settings.ollama_context != d.parameters["context"]:
            raise GenerationError(
                "Worker settings changed. Align the API and worker, then regenerate."
            )
        picks = []
        for i, group in enumerate(batches(rows, settings.ollama_context), 1):
            with Database.begin() as db:
                if not db.execute(
                    update(Draft)
                    .where(Draft.id == did, Draft.lease == lease)
                    .values(due=expiry(), parameters={**d.parameters, "batch": i})
                ).rowcount:
                    return
            picks.extend(model.extract(item.mode, group))
        claims = compose(item, rows, picks)
        with Database.begin() as db:
            current, active = locked(db, did)
            if not active or active.lease != lease:
                return
            rid = db.scalar(
                select(Revision.id)
                .where(Revision.session_id == item.id)
                .order_by(Revision.number.desc())
                .limit(1)
            )
            if rid != active.revision_id:
                raise GenerationError("Transcript changed. Use the latest revision.")
            db.execute(
                update(Draft)
                .where(Draft.revision_id == rid, Draft.state == "ready")
                .values(state="stale")
            )
            db.execute(
                update(Output)
                .where(Output.revision_id == rid, Output.approval != "rejected")
                .values(approval="stale")
            )
            for claim in claims:
                add_claim(db, current, active, claim)
            active.parameters = {
                **active.parameters,
                "digest": model.version,
                "retries": model.retries,
            }
            active.state = "ready"
            active.finished_at = now()
            active.lease = None
            end_run(db, active, "completed")
            db.add(
                Audit(
                    actor_id=current.owner_id, session_id=item.id, event="draft_ready"
                )
            )
        return
    except GenerationError as exc:
        error = str(exc)
    except MemoryError:
        error = "Insufficient memory. Choose a smaller model."
    except Exception as exc:
        logging.getLogger("mozhipin").error(
            "Draft generation failed (%s)", type(exc).__name__
        )
        error = "Could not create a draft. Check the worker or review manually."
    finally:
        if model:
            model.close()
    with Database.begin() as db:
        item, d = locked(db, did)
        if d and d.lease == lease:
            d.state = "failed"
            d.finished_at = now()
            d.error = error
            d.lease = None
            end_run(db, d, "failed")
            db.add(
                Audit(
                    actor_id=item.owner_id,
                    session_id=item.id,
                    event="generate",
                    outcome="failed",
                )
            )

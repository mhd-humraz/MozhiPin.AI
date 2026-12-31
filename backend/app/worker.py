"""Run one Celery worker with the solo pool. PostgreSQL owns cancellation and checkpoints."""

import gc
import logging
from contextlib import contextmanager
from datetime import timedelta
from threading import Event, Thread
from uuid import UUID, uuid4

import numpy as np
from sqlalchemy import select, update

from .config import settings
from .db import Database, now
from .models import Audit, Job, Revision, Segment, Session
from .services import speech
from .services.generation import generate as generate
from .services.audio import DecodeFailure, decode
from .services.queue import celery, claim, end_runs, locked
from .services.storage import visible
from .services.inference_slot import inference_slot

log = logging.getLogger("mozhipin.worker")


class Superseded(Exception):
    pass


@contextmanager
def heartbeat(jid, lease):
    done = Event()
    cancelled = Event()

    def check():
        if cancelled.is_set():
            raise Superseded()

    def beat():
        while not done.wait(2):
            try:
                with Database.begin() as db:
                    if not db.execute(
                        update(Job)
                        .where(
                            Job.id == jid,
                            Job.lease == lease,
                            Job.state == "running",
                            Job.session_id.in_(select(Session.id).where(visible())),
                        )
                        .values(due=now() + timedelta(seconds=120))
                    ).rowcount:
                        cancelled.set()
                        return
            except Exception:
                log.warning("Worker heartbeat interrupted")

    thread = Thread(target=beat, daemon=True)
    thread.start()
    try:
        yield check
    finally:
        done.set()
        thread.join(timeout=2)


def save(jid, lease, stage, progress=0, checkpoint=None, rows=None, error=None):
    with Database.begin() as db:
        item, job = locked(db, jid)
        if not job or job.state != "running" or job.lease != lease:
            raise Superseded()
        job.stage = stage
        job.progress = max(progress, job.progress)
        if checkpoint is not None:
            job.checkpoint = checkpoint
        if rows is not None:
            revision = Revision(session_id=item.id, number=0)
            db.add(revision)
            db.flush()
            for i, row in enumerate(rows):
                db.add(
                    Segment(
                        revision_id=revision.id, position=i, source_id=uuid4(), **row
                    )
                )
            job.state = "completed"
            item.state = "ready"
            job.checkpoint = {}
            db.add(
                Audit(actor_id=item.owner_id, session_id=item.id, event="transcribed")
            )
        elif error:
            job.error = error
            job.state = item.state = "failed"
        if job.state != "running":
            job.lease = None
            end_runs(db, jid, job.state)


def process(jid, lease, media, language, checkpoint, check):
    file, n = decode(media, check=check)
    with file:
        pcm = np.memmap(file, dtype="<i2", mode="r", shape=(n // 2,))
        save(jid, lease, "detecting speech", 10)
        intervals = []
        for interval in speech.windows(pcm):
            check()
            intervals.append(interval)
        check()
        device = speech.choose_device()
        signature = [
            media.sha256,
            settings.whisper_model,
            language,
            settings.whisper_hotwords,
            "ordered-overlap-v1",
            speech.model_identity(settings.model_dir),
        ]
        if checkpoint.get("signature") != signature:
            checkpoint = {}
        rows = checkpoint.get("rows", [])
        missed = checkpoint.get("missed", 0)
        for i, (start, end) in enumerate(intervals):
            check()
            if end <= checkpoint.get("until", 0):
                continue
            save(jid, lease, "transcribing", 15 + int(i * 80 / len(intervals)))
            try:
                batch = speech.recognize(
                    pcm[start:end], start, media.duration_ms, language, device
                )
            except (RuntimeError, MemoryError):
                if device != "cuda":
                    raise
                speech.load_model.cache_clear()
                gc.collect()
                device = "cpu"
                save(jid, lease, "retrying on CPU")
                batch = speech.recognize(
                    pcm[start:end], start, media.duration_ms, language, device
                )
            check()
            if batch:
                rows = speech.merge_rows(rows, batch)
            else:
                missed += 1
            save(
                jid,
                lease,
                "transcribing",
                15 + int((i + 1) * 80 / len(intervals)),
                checkpoint={
                    "signature": signature,
                    "until": end,
                    "rows": rows,
                    "missed": missed,
                },
            )
        if intervals and not rows:
            save(
                jid,
                lease,
                "no transcript",
                checkpoint={},
                error="Speech was detected but no text was recovered. Check the source and retry with another model.",
            )
            return
        save(jid, lease, "saving", 97)
        stage = "ready" if rows else "No speech detected"
        if missed:
            stage = f"Review audio. {missed} speech windows returned no text."
        save(jid, lease, stage, 100, rows=rows)


@celery.task(name="mozhipin.transcribe")
def transcribe(identifier):
    with inference_slot() as acquired:
        if not acquired:
            return  # Database dispatch will reissue the queued delivery.
        try:
            return transcribe_one(identifier)
        finally:
            speech.load_model.cache_clear()
            gc.collect()


def transcribe_one(identifier):
    jid = UUID(identifier)
    work = claim(jid)
    if not work:
        return
    lease = work[0]
    with heartbeat(jid, lease) as check:
        try:
            process(jid, *work, check)
            return
        except Superseded:
            return
        except speech.MissingModel:
            message = "Install the configured multilingual model locally, restart the worker and retry."
        except DecodeFailure:
            message = "Audio could not be decoded. Check the original file and import a valid copy."
        except (MemoryError, RuntimeError):
            message = "Recognition failed. Check model compatibility and memory, try CPU or a smaller model, then retry."
        except Exception as exc:
            log.error("Recognition failed (%s)", type(exc).__name__)
            message = "Processing failed. Check the worker and disk space, then retry."
        try:
            save(jid, lease, "failed", error=message)
        except Superseded:
            pass

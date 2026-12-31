"""Opt-in real Redis/Celery recovery test; ASR and Ollama outputs are fictional fixtures.

Run with a dedicated TEST_REDIS_URL; this never shuts down or flushes that Redis.
"""

import os
import subprocess
import sys
import time
from datetime import timedelta
from uuid import UUID, uuid4

from conftest import root
from test_api import create

SCRIPT = """
import sys, time
from app.worker import celery
from app.services import speech
from app.services.ollama import Ollama, Pick
speech.windows = lambda pcm: [(0, len(pcm))]
speech.choose_device = lambda: "cpu"
def recognize(*args):
    if sys.argv[1] == "slow": time.sleep(30)
    return [dict(start_ms=0, end_ms=900, text="Submit the report tomorrow.", speaker="Unknown", uncertain=False, recognition={"model": "synthetic-fixture"})]
speech.recognize = recognize
Ollama.extract = lambda self, mode, lines: [Pick(source=lines[0]["id"], kind="assignment", important=True)]
celery.worker_main(["worker", "--pool=solo", "--concurrency=1", "--loglevel=WARNING", "--without-gossip", "--without-mingle", "--without-heartbeat"])
"""


def test_real_broker_worker_kill_restart(client, auth, clips, tmp_path):
    from app.config import settings
    from app.db import Database, now
    from app.models import Job, ModelRun, Revision
    from app.services.queue import dispatch, celery
    from sqlalchemy import select

    assert os.getenv("TEST_REDIS_URL") and settings.broker
    script = tmp_path / "fixture_worker.py"
    script.write_text(SCRIPT)
    workers = []
    env = {
        **os.environ,
        "PYTHONPATH": str(root / "backend"),
        "DATABASE_URL": settings.url,
        "REDIS_URL": settings.broker,
        "STORAGE_DIR": str(settings.media),
    }

    def launch(mode):
        proc = subprocess.Popen(
            [sys.executable, str(script), mode],
            cwd=root,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        workers.append(proc)
        return proc

    def until(read, predicate, timeout=35):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            value = read()
            if predicate(value):
                return value
            time.sleep(0.2)
        raise AssertionError(f"Timed out waiting for state: {value}")

    path = create(client, auth)
    job = None
    try:
        assert (
            client.put(
                path + "/media?format=wav",
                headers=auth,
                content=clips("wav").read_bytes(),
            ).status_code
            == 200
        )
        job = client.post(
            path + "/process", headers=auth | {"Idempotency-Key": str(uuid4())}
        ).json()
        jid = UUID(job["id"])
        url = "/api/v1/jobs/" + str(jid)
        read = lambda: client.get(url, headers=auth).json()
        first = launch("slow")
        dispatch()
        until(read, lambda v: v["state"] == "running" and v["stage"] == "transcribing")
        first.kill()
        first.wait(timeout=10)
        # Accelerate the actual lease-expiry branch; not a 120-second timing test.
        with Database.begin() as db:
            db.get(Job, jid).due = now() - timedelta(seconds=1)
        second = launch("fast")
        dispatch()
        result = until(read, lambda v: v["state"] in ("completed", "failed"))
        assert result["state"] == "completed" and result["attempt"] == 2
        assert second.poll() is None
        transcript = client.get(path + "/transcript", headers=auth).json()
        assert transcript["number"] == 0 and len(transcript["segments"]) == 1
        # Re-delivery after successful publication cannot create a second revision.
        celery.send_task("mozhipin.transcribe", args=[str(jid)], retry=False)
        draft = client.post(
            path + "/regenerate",
            headers=auth | {"Idempotency-Key": str(uuid4())},
            json={"expected_revision": transcript["revision_id"]},
        )
        assert draft.status_code == 202, draft.text
        review = until(
            lambda: client.get(path + "/review", headers=auth).json(),
            lambda v: bool(v["history"])
            and v["history"][0]["state"] in ("ready", "failed"),
        )
        assert review["history"][0]["state"] == "ready" and review["outputs"]
        with Database() as db:
            runs = list(
                db.scalars(
                    select(ModelRun)
                    .where(ModelRun.job_id == jid, ModelRun.stage == "asr")
                    .order_by(ModelRun.attempt)
                )
            )
            assert [r.status for r in runs] == ["interrupted", "completed"]
            assert (
                len(
                    list(
                        db.scalars(
                            select(Revision).where(
                                Revision.session_id == UUID(path.rsplit("/", 1)[1])
                            )
                        )
                    )
                )
                == 1
            )
    finally:
        for worker in workers:
            if worker.poll() is None:
                worker.terminate()
                try:
                    worker.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    worker.kill()
                    worker.wait(timeout=5)
        client.delete(path, headers=auth)

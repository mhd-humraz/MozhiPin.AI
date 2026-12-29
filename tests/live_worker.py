"""Run explicitly against a dedicated TEST_REDIS_URL and the local Small model."""

import os
import subprocess
import sys
import time
from uuid import uuid4

from conftest import root
from test_api import create


def test_real_worker(client, auth):
    from app.config import settings

    assert os.environ.get("TEST_REDIS_URL") and settings.broker
    clip = root / "research" / "data" / "synthetic" / "en.wav"
    assert clip.is_file() and (settings.model_dir / "model.bin").is_file()
    child = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "celery",
            "-A",
            "app.worker:celery",
            "worker",
            "--pool=solo",
            "--concurrency=1",
            "--loglevel=WARNING",
            "--without-gossip",
            "--without-mingle",
        ],
        cwd=root,
        env={
            **os.environ,
            "DATABASE_URL": settings.url,
            "REDIS_URL": settings.broker,
            "PYTHONPATH": str(root / "backend"),
            "STORAGE_DIR": str(settings.media),
        },
    )
    try:
        path = create(client, auth, language="en")
        assert (
            client.put(
                path + "/media?format=wav", headers=auth, content=clip.read_bytes()
            ).status_code
            == 200
        )
        job = client.post(
            path + "/process", headers=auth | {"Idempotency-Key": str(uuid4())}
        ).json()
        states = []
        for _ in range(240):
            assert child.poll() is None
            latest = client.get("/api/v1/jobs/" + job["id"], headers=auth).json()
            if latest["state"] not in states:
                states.append(latest["state"])
            if latest["state"] in ("completed", "failed"):
                break
            time.sleep(1)
        print("Observed job states", states)
        assert latest["state"] == "completed", latest
        doc = client.get(path + "/transcript", headers=auth).json()
        assert doc["number"] == 0 and doc["segments"]
        print("Synthetic English result", doc["segments"][0]["text"])
        assert client.delete(path, headers=auth).status_code == 200
    finally:
        child.terminate()
        child.wait(timeout=20)

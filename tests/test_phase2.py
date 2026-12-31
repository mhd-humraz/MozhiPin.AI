"""Deterministic integration tests. The live model and Redis check runs separately."""

import io
import wave
from datetime import timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from conftest import sign_in
from test_api import create


@pytest.fixture
def source(client, auth, clips):
    path = create(client, auth, language="ml")
    response = client.put(
        path + "/media?format=wav", headers=auth, content=clips("wav").read_bytes()
    )
    assert response.status_code == 200
    yield path
    client.delete(path, headers=auth)


def start(client, auth, path):
    headers = auth | {"Idempotency-Key": str(uuid4())}
    result = client.post(path + "/process", headers=headers)
    assert result.status_code == 202, result.text
    assert result.json() == client.post(path + "/process", headers=headers).json()
    return "/api/v1/jobs/" + result.json()["id"]


def recognized(samples, offset, limit, language, device):
    return [
        dict(
            text="പരീക്ഷണം",
            speaker="Unknown",
            start_ms=offset // 16,
            end_ms=min(limit, offset // 16 + 300),
            uncertain=True,
            recognition={"language": language, "device": device, "model": "fixture"},
        )
    ]


@pytest.fixture
def speech_fixture(monkeypatch):
    from app.services import speech

    monkeypatch.setattr(speech, "windows", lambda data: [(0, 7000), (8000, 15000)])
    monkeypatch.setattr(speech, "recognize", recognized)
    monkeypatch.setattr(speech, "choose_device", lambda: "cpu")
    return speech


def test_audio_and_tab_consent(client, auth, clips):
    from app.db import now

    stamp = now().isoformat()
    path = create(
        client,
        auth,
        source="tab",
        source_host="example.org",
        confirmed_at=stamp,
        notice_version="2",
        interrupted=True,
    )
    headers = auth | {"Idempotency-Key": str(uuid4())}
    assert client.post(path + "/process", headers=headers).status_code == 422
    data = clips("webm").read_bytes()
    result = client.put(path + "/media?format=webm", headers=auth, content=data).json()
    assert result["source"] == "tab" and result["state"] == "incomplete"
    with wave.open(
        io.BytesIO(client.get(path + "/audio", headers=auth).content)
    ) as track:
        assert (track.getframerate(), track.getnchannels(), track.getsampwidth()) == (
            16000,
            1,
            2,
        )
        assert abs(track.getnframes() - 16000) < 200
    client.delete(path, headers=auth)


def test_silent_audio(client, auth, clips):
    from app.worker import transcribe

    path = create(client, auth)
    data = clips("wav", "anullsrc=r=16000:cl=mono:d=2").read_bytes()
    client.put(path + "/media?format=wav", headers=auth, content=data)
    job = start(client, auth, path)
    transcribe.run(job.split("/")[-1])
    result = client.get(job, headers=auth).json()
    assert result["state"] == "completed" and result["stage"] == "No speech detected"
    assert client.get(path + "/transcript", headers=auth).json()["segments"] == []
    client.delete(path, headers=auth)


def test_revision_isolation_and_restart(source, client, auth, accounts, speech_fixture):
    from app.db import engine
    from app.worker import transcribe

    job = start(client, auth, source)
    transcribe.run(job.split("/")[-1])
    transcribe.run(job.split("/")[-1])
    assert "completed" in client.get(job + "/events", headers=auth).text
    path = source + "/transcript"
    before = client.get(path, headers=auth).json()
    assert len(before["history"]) == 1
    original = before["segments"][0]
    assert original["speaker"] == "Unknown" and original["uncertain"]
    edit = "/api/v1/segments/" + original["id"]
    payload = dict(
        expected_revision=before["revision_id"], text="തിരുത്തൽ", speaker="Lecturer"
    )
    other = sign_in(client, accounts[1])
    for url in (source + "/audio", source + "/job", path, job, job + "/events"):
        assert client.get(url, headers=other).status_code == 404
    assert client.post(job + "/cancel", headers=other).status_code == 404
    assert (
        client.post(
            source + "/process", headers=other | {"Idempotency-Key": str(uuid4())}
        ).status_code
        == 404
    )
    assert client.patch(edit, json=payload, headers=other).status_code == 404
    assert client.patch(edit, json=payload, headers=auth).status_code == 200
    assert client.patch(edit, json=payload, headers=auth).status_code == 409
    engine.dispose()
    after = client.get(path, headers=auth).json()
    latest = after["segments"][0]
    assert after["number"] == 1 and len(after["history"]) == 2
    assert (
        latest["source_id"] == original["source_id"] and latest["id"] != original["id"]
    )
    assert latest["text"] == "തിരുത്തൽ" and latest["speaker"] == "Lecturer"
    assert latest["original"] == original["text"]
    assert (
        client.get(path + "?revision=" + before["revision_id"], headers=auth).json()[
            "segments"
        ]
        == before["segments"]
    )


def test_cancellation_and_stale_worker(source, client, auth):
    from app.services.queue import claim
    from app.worker import Superseded, save

    job = start(client, auth, source)
    jid = UUID(job.split("/")[-1])
    lease, *_ = claim(jid)
    assert not claim(jid)
    assert client.post(job + "/cancel", headers=auth).json()["state"] == "cancelled"
    with pytest.raises(Superseded):
        save(jid, lease, "ready", 100, rows=[])
    assert client.post(job + "/retry", headers=auth).json()["state"] == "queued"
    lease, *_ = claim(jid)
    client.delete(source, headers=auth)
    with pytest.raises(Superseded):
        save(jid, lease, "ready", 100, rows=[])
    assert client.get(job, headers=auth).status_code == 404


def test_crash_requeue(source, client, auth, monkeypatch):
    from app.db import Database, now
    from app.models import Job
    from app.services.queue import celery, claim, dispatch
    from app.worker import Superseded, save

    jid = UUID(start(client, auth, source).split("/")[-1])
    lease, *_ = claim(jid)
    with Database.begin() as db:
        db.get(Job, jid).due = now() - timedelta(seconds=1)
    sent = []
    monkeypatch.setattr(
        celery, "send_task", lambda name, **options: sent.extend(options["args"])
    )
    dispatch()
    assert sent == [str(jid)]
    assert claim(jid)[0] != lease
    with pytest.raises(Superseded):
        save(jid, lease, "ready", 100, rows=[])


def test_checkpoint_retry(source, client, auth, speech_fixture, monkeypatch):
    from app.worker import transcribe

    calls = []

    def unstable(*args):
        calls.append(args[1])
        if len(calls) == 2:
            raise speech_fixture.MissingModel()
        return recognized(*args)

    monkeypatch.setattr(speech_fixture, "recognize", unstable)
    job = start(client, auth, source)
    jid = job.split("/")[-1]
    transcribe.run(jid)
    assert "Install" in client.get(job, headers=auth).json()["error"]
    assert client.get(source + "/transcript", headers=auth).status_code == 404
    client.post(job + "/retry", headers=auth)
    transcribe.run(jid)
    assert calls == [0, 8000, 8000]
    assert len(client.get(source + "/transcript", headers=auth).json()["segments"]) == 2


def test_gpu_fallback(source, client, auth, speech_fixture, monkeypatch):
    from app.worker import transcribe

    calls = []

    def recognize(*args):
        calls.append(args[-1])
        if args[-1] == "cuda":
            raise RuntimeError("out of memory")
        return recognized(*args)

    monkeypatch.setattr(speech_fixture, "choose_device", lambda: "cuda")
    monkeypatch.setattr(speech_fixture, "recognize", recognize)
    job = start(client, auth, source)
    transcribe.run(job.split("/")[-1])
    assert calls == ["cuda", "cpu", "cpu"]
    assert client.get(job, headers=auth).json()["state"] == "completed"


def test_time_mapping_and_language(monkeypatch, service):
    import numpy as np
    from app.services import speech

    observed = []

    def transcribe(data, **kwargs):
        observed.append(kwargs)
        return [
            SimpleNamespace(
                start=0.25,
                end=0.9,
                text="test",
                avg_logprob=-0.2,
                no_speech_prob=0.1,
                compression_ratio=1,
            )
        ], SimpleNamespace(language="en", language_probability=0.9)

    monkeypatch.setattr(
        speech, "load_model", lambda *args: SimpleNamespace(transcribe=transcribe)
    )
    for lang in ("en", "ml", "mixed", "auto"):
        result = speech.recognize(np.zeros(16000), 16000 * 25, 25800, lang, "cpu")
        assert (result[0]["start_ms"], result[0]["end_ms"]) == (25250, 25800)
    assert [k["language"] for k in observed] == ["en", "ml", None, None]
    assert all(k["task"] == "transcribe" for k in observed)


def test_unrecognized_speech_is_not_silence(
    source, client, auth, speech_fixture, monkeypatch
):
    from app.worker import transcribe

    monkeypatch.setattr(speech_fixture, "recognize", lambda *args: [])
    job = start(client, auth, source)
    transcribe.run(job.split("/")[-1])
    result = client.get(job, headers=auth).json()
    assert result["state"] == "failed" and "Speech was detected" in result["error"]
    assert client.get(source + "/transcript", headers=auth).status_code == 404


def test_corrupt_source_after_intake(source, client, auth):
    from app.config import settings
    from app.worker import transcribe

    next(settings.media.glob("*.media")).write_bytes(b"broken")
    job = start(client, auth, source)
    transcribe.run(job.split("/")[-1])
    assert client.get(job, headers=auth).json()["state"] == "failed"
    assert client.get(source + "/audio", headers=auth).status_code == 422


def test_extract_video_audio(client, auth, tmp_path):
    import subprocess

    path = create(client, auth)
    mp4 = tmp_path / "input.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=size=32x32:duration=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=330:duration=2",
            "-c:v",
            "mpeg4",
            "-c:a",
            "aac",
            str(mp4),
        ],
        check=True,
    )
    result = client.put(
        path + "/media?format=mp4", headers=auth, content=mp4.read_bytes()
    )
    assert result.status_code == 200
    wav = client.get(path + "/audio", headers=auth)
    with wave.open(io.BytesIO(wav.content)) as track:
        assert track.getframerate() == 16000 and 31500 < track.getnframes() < 33000
    client.delete(path, headers=auth)


def test_deleted_job_interrupts_active_decoder(source, client, auth, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    import sys
    from tempfile import TemporaryFile
    from app import worker
    from app.services.audio import run_decoder

    started = Event()

    def slow_decode(media, check):
        with TemporaryFile() as output:
            started.set()
            run_decoder(
                [sys.executable, "-c", "import time; time.sleep(30)"],
                output,
                check=check,
            )
        raise AssertionError("Deleted job must cancel decoding")

    monkeypatch.setattr(worker, "decode", slow_decode)
    job = start(client, auth, source)
    with ThreadPoolExecutor(max_workers=1) as pool:
        running = pool.submit(worker.transcribe.run, job.split("/")[-1])
        assert started.wait(5)
        assert client.delete(source, headers=auth).status_code == 200
        running.result(timeout=8)
    assert client.get(job, headers=auth).status_code == 404
    assert client.get(source + "/transcript", headers=auth).status_code == 404

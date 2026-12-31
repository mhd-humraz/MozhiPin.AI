from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from conftest import sign_in

S = "/api/v1/sessions"
A = "/api/v1/auth"
meta = dict(
    title="പാഠം One",
    recorded_at="2026-12-29T12:00",
    time_zone="Asia/Kolkata",
    mode="academic",
    language="mixed",
    consent=True,
    notice_version="1",
)


def create(client, auth, **changes):
    res = client.post(
        S, headers={**auth, "Idempotency-Key": str(uuid4())}, json=meta | changes
    )
    assert res.status_code == 201, res.text
    return S + "/" + res.json()["id"]


def test_health_login_logout(client, accounts, auth):
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    assert client.get(S).status_code == 401
    assert (
        client.get(S, headers=auth | {"Origin": "https://example.com"}).status_code
        == 403
    )
    assert (
        client.post(A + "/login", json=accounts[0] | {"password": "x" * 16}).status_code
        == 401
    )
    assert client.post(A + "/logout", headers=auth).status_code == 200
    assert client.get(S, headers=auth).status_code == 401


@pytest.mark.parametrize(
    "change",
    [
        {"consent": False},
        {"consent": 1},
        {"consent": "true"},
        {"time_zone": "Unknown"},
        {"title": " "},
        {"notice_version": "0"},
        {"language": "none"},
        {"retention_days": 0},
        {"recorded_at": "bad"},
    ],
)
def test_fields(change, client, auth):
    res = client.post(
        S, json=meta | change, headers=auth | {"Idempotency-Key": str(uuid4())}
    )
    assert res.status_code == 422 and set(res.json()) == {
        "request_id",
        "retry",
        "message",
        "code",
    }
    assert client.get(S, headers=auth).json() == []


def test_idempotency(client, auth, clips):
    headers = auth | {"Idempotency-Key": str(uuid4())}
    first = client.post(S, json=meta, headers=headers).json()
    assert first == client.post(S, json=meta, headers=headers).json()
    assert (
        client.post(S, json=meta | {"title": "different"}, headers=headers).status_code
        == 409
    )
    path = S + "/" + first["id"] + "/media?format=wav"
    data = clips("wav").read_bytes()
    initial = client.put(path, content=data, headers=auth)
    assert initial.status_code == 200, initial.text
    assert initial.json() == client.put(path, content=data, headers=auth).json()
    assert (
        client.put(
            path,
            content=clips("wav", "sine=frequency=330:duration=1").read_bytes(),
            headers=auth,
        ).status_code
        == 409
    )
    assert len(client.get(S, headers=auth).json()) == 1
    client.delete(S + "/" + first["id"], headers=auth)


@pytest.mark.parametrize("ext", ["mp3", "wav", "m4a", "webm", "mp4"])
def test_format_and_isolation(client, auth, accounts, ext, clips):
    from app.config import settings

    path = create(client, auth)
    data = clips(ext).read_bytes()
    upload = path + "/media?format=" + ext
    second = sign_in(client, accounts[1])
    assert client.put(upload, headers=second, content=data).status_code == 404
    res = client.put(upload, headers=auth, content=data)
    assert res.status_code == 200, res.text
    info = res.json()["media"]
    assert info["validated"] and 900 <= info["duration_ms"] <= 1100
    assert info["size_bytes"] == len(data) and info["format"] == ext
    assert (
        client.get(path + "/media", headers=auth | {"Range": "bytes=0-9"}).content
        == data[:10]
    )
    assert client.get(S, headers=second).json() == []
    for verb, suffix in [("GET", ""), ("GET", "/media"), ("DELETE", "")]:
        assert client.request(verb, path + suffix, headers=second).status_code == 404
    assert (
        client.patch(path, json={"retention_days": 5}, headers=second).status_code
        == 404
    )
    assert client.get(path, headers=auth).json()["notice_version"] == "1"
    assert (
        client.get(S + "?q=പാഠം&mode=academic", headers=auth).json()[0]["title"]
        == meta["title"]
    )
    assert client.get(S + "?mode=meeting", headers=auth).json() == []
    assert client.delete(path, headers=auth).status_code == 200
    assert client.get(path + "/media", headers=auth).status_code == 404
    assert not list(settings.media.iterdir())


def test_invalid(client, auth, clips):
    from app.config import settings

    path = create(client, auth)
    video = clips("mp4", "color=red:size=32x32:duration=1").read_bytes()
    for ext, data in [
        ("mp3", b""),
        ("wav", b"garbage"),
        ("mp3", clips("wav").read_bytes()),
        ("mp4", video),
        ("exe", b"abc"),
    ]:
        res = client.put(path + "/media?format=" + ext, headers=auth, content=data)
        assert res.status_code == 422, res.text
    assert (
        client.put(
            path + "/media?format=wav",
            headers=auth | {"Content-Length": str(250 * 1024 * 1024 + 1)},
            content=b"a",
        ).status_code
        == 413
    )
    assert not list(settings.media.iterdir())
    client.delete(path, headers=auth)


def test_expiry(client, auth, clips):
    from app.config import settings
    from app.db import Database, now
    from app.models import Session
    from app.services.storage import sweep

    path = create(client, auth)
    assert (
        client.patch(path, headers=auth, json={"retention_days": 1}).status_code == 200
    )
    assert (
        client.put(
            path + "/media?format=wav", headers=auth, content=clips("wav").read_bytes()
        ).status_code
        == 200
    )
    with Database.begin() as db:
        db.get(Session, UUID(path.split("/")[-1])).retention_until = now() - timedelta(
            seconds=2
        )
    assert client.get(path, headers=auth).status_code == 404
    sweep()
    assert not list(settings.media.iterdir())


def test_restart(service, client, auth, clips):
    from app.db import engine
    from fastapi.testclient import TestClient

    path = create(client, auth)
    assert (
        client.put(
            path + "/media?format=wav", headers=auth, content=clips("wav").read_bytes()
        ).status_code
        == 200
    )
    engine.dispose()
    with TestClient(service) as reopened:
        assert reopened.get(path, headers=auth).json()["state"] == "imported"
        reopened.delete(path, headers=auth)


def test_boundaries(clips):
    from app.errors import Problem
    from app.services.media import LIMIT, check_size, inspect_media

    check_size(LIMIT)
    with pytest.raises(Problem):
        check_size(LIMIT + 1)
    for length in [3600, 3601]:
        path = clips("wav", f"anullsrc=r=8000:cl=mono:d={length}")
        if length == 3600:
            assert inspect_media(path, "wav")["duration_ms"] == 3600000
        else:
            with pytest.raises(Problem, match="60 minutes"):
                inspect_media(path, "wav")


def test_password_and_revocation(client, accounts):
    import secrets

    owner = accounts[1]
    first = sign_in(client, owner)
    second = sign_in(client, owner)
    fresh = secrets.token_urlsafe(20)
    assert (
        client.post(
            A + "/password", headers=first, json={"current": fresh, "password": fresh}
        ).status_code
        == 403
    )
    assert (
        client.post(
            A + "/password",
            headers=first,
            json={"current": owner["password"], "password": fresh},
        ).status_code
        == 200
    )
    assert client.get(S, headers=second).status_code == 401
    owner["password"] = fresh
    assert sign_in(client, owner)


def test_full_size_file(client, auth, tmp_path):
    """A PCM WAV with header and data totaling exactly 250 MiB."""
    import wave

    from app.services.media import LIMIT

    f = tmp_path / "limit.wav"
    with wave.open(str(f), "wb") as wav:
        wav.setparams((2, 2, 48000, 0, "NONE", "NONE"))
        for _ in range(249):
            wav.writeframesraw(bytes(1024 * 1024))
        wav.writeframesraw(bytes(1024 * 1024 - 44))
    assert f.stat().st_size == LIMIT
    path = create(client, auth)
    with f.open("rb") as stream:
        res = client.put(path + "/media?format=wav", headers=auth, content=stream)
    assert res.status_code == 200, res.text
    assert res.json()["media"]["size_bytes"] == LIMIT
    client.delete(path, headers=auth)


def test_segment_duration_and_revision_constraints(client, auth, clips):
    from app.db import Database
    from app.models import Evidence, Output, Revision, Segment
    from sqlalchemy.exc import IntegrityError

    sid = create(client, auth)
    assert (
        client.put(
            sid + "/media?format=wav", headers=auth, content=clips("wav").read_bytes()
        ).status_code
        == 200
    )
    with Database.begin() as db:
        versions = [
            Revision(session_id=UUID(sid.split("/")[-1]), number=i) for i in (0, 1)
        ]
        db.add_all(versions)
        db.flush()

        def segment(end):
            return Segment(
                revision_id=versions[0].id,
                source_id=uuid4(),
                position=0,
                start_ms=0,
                end_ms=end,
                text="synthetic test",
                uncertain=True,
            )

        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(segment(1001))
            db.flush()
        valid = segment(1000)
        output = Output(
            revision_id=versions[1].id,
            kind="test",
            body="constraint fixture",
            version=1,
            approval="draft",
        )
        db.add_all([valid, output])
        db.flush()
        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(
                Evidence(
                    output_id=output.id, segment_id=valid.id, revision_id=versions[1].id
                )
            )
            db.flush()
    client.delete(sid, headers=auth)


def test_deleted_request_cannot_resurrect_session(client, auth, accounts):
    headers = auth | {"Idempotency-Key": str(uuid4())}
    initial = client.post(S, json=meta, headers=headers)
    assert initial.status_code == 201
    sid = initial.json()["id"]
    assert client.delete(S + "/" + sid, headers=auth).status_code == 200
    repeated = client.post(S, json=meta, headers=headers)
    assert repeated.status_code == 410
    assert client.get(S + "/" + sid, headers=auth).status_code == 404
    # The same arbitrary request ID used by someone else is an independent key.
    other = sign_in(client, accounts[1])
    response = client.post(
        S, json=meta, headers=other | {"Idempotency-Key": headers["Idempotency-Key"]}
    )
    assert response.status_code == 201
    assert response.json()["id"] != sid
    client.delete(S + "/" + response.json()["id"], headers=other)


def test_history_pagination_and_stats_owner_scope(client, auth, accounts, clips):
    paths = []
    other = sign_in(client, accounts[1])
    for index in range(3):
        path = create(
            client,
            auth,
            title=f"Pagination sample {index}",
            mode="meeting" if index == 2 else "academic",
        )
        paths.append(path)
        assert (
            client.put(
                path + "/media?format=wav",
                headers=auth,
                content=clips("wav").read_bytes(),
            ).status_code
            == 200
        )
    other_path = create(client, other, title="Pagination private")
    assert (
        client.put(
            other_path + "/media?format=wav",
            headers=other,
            content=clips("wav").read_bytes(),
        ).status_code
        == 200
    )
    first = client.get(S + "?q=Pagination&limit=2", headers=auth).json()
    second = client.get(S + "?q=Pagination&limit=2&offset=2", headers=auth).json()
    assert len(first) == 2 and len(second) == 1
    assert {r["id"] for r in first + second} == {p.rsplit("/", 1)[1] for p in paths}
    stats = client.get(S + "/stats", headers=auth).json()
    assert stats == {"recordings": 3, "duration_ms": 3000, "academic": 2, "meetings": 1}
    assert client.get(S + "/stats", headers=other).json()["recordings"] == 1
    for p in paths:
        client.delete(p, headers=auth)
    client.delete(other_path, headers=other)

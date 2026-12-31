from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete

A = "/api/v1/auth/login"


@pytest.fixture
def clean_window(service):
    from app.db import Database
    from app.models import LoginThrottle

    def reset():
        with Database.begin() as db:
            db.execute(delete(LoginThrottle))

    reset()
    yield
    reset()


def test_login_limit_concurrent_case_insensitive_and_expiry(
    client, accounts, clean_window
):
    from app.db import Database, now
    from app.models import LoginThrottle

    account = accounts[0]

    def attempt(i):
        name = account["username"].upper() if i % 2 else account["username"]
        return client.post(
            A, json={"username": name, "password": "incorrect-password"}
        ).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sorted(pool.map(attempt, range(6))) == [401] * 5 + [429]
    assert client.post(A, json=account).status_code == 429
    assert client.post(A, json=accounts[1]).status_code == 200
    with Database.begin() as db:
        row = db.get(LoginThrottle, 1)
        assert row.failures == 5
        assert len(row.accounts) == 1
        row.expires_at = now() - timedelta(seconds=1)
    assert client.post(A, json=account).status_code == 200


def test_unknown_user_and_global_limit(client, accounts, clean_window):
    from app.db import Database
    from app.models import LoginThrottle

    unknown = {
        "username": "unknown-" + uuid4().hex[:12],
        "password": "incorrect-password",
    }
    for _ in range(5):
        assert client.post(A, json=unknown).status_code == 401
    assert client.post(A, json=unknown).status_code == 429
    with Database.begin() as db:
        row = db.get(LoginThrottle, 1)
        row.failures = 30
    assert client.post(A, json=accounts[0]).status_code == 429


def test_recording_window_extends_valid_login_and_cannot_revive_revoked(
    client, accounts, clean_window
):
    from datetime import timedelta
    from app.db import Database, now
    from app.models import Login
    from app.services.auth import digest
    from sqlalchemy import select
    from conftest import sign_in

    headers = sign_in(client, accounts[0])
    token = headers["Authorization"].split()[1]
    with Database.begin() as db:
        row = db.scalar(select(Login).where(Login.token_hash == digest(token)))
        row.expires_at = now() + timedelta(seconds=20)
    before = now()
    result = client.post("/api/v1/auth/recording-window", headers=headers)
    assert result.status_code == 200
    from datetime import datetime

    assert datetime.fromisoformat(result.json()["expires_at"]) >= before + timedelta(
        minutes=65
    )
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert (
        client.post("/api/v1/auth/recording-window", headers=headers).status_code == 401
    )


def test_recording_window_absolute_cap(client, accounts, clean_window):
    from datetime import timedelta
    from app.db import Database, now
    from app.models import Login
    from app.services.auth import digest
    from sqlalchemy import select
    from conftest import sign_in

    headers = sign_in(client, accounts[0])
    token = headers["Authorization"].split()[1]
    with Database.begin() as db:
        row = db.scalar(select(Login).where(Login.token_hash == digest(token)))
        row.created_at = now() - timedelta(hours=23, minutes=30)
        row.expires_at = now() + timedelta(minutes=10)
    assert (
        client.post("/api/v1/auth/recording-window", headers=headers).status_code == 409
    )

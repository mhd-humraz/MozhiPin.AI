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

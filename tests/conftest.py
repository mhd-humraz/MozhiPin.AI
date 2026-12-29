"""Each run owns an isolated PostgreSQL schema and a temporary media directory."""

import secrets
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))


@pytest.fixture(scope="session")
def service(tmp_path_factory):
    import os

    from app.config import settings
    from pydantic import SecretStr

    settings.redis_password = None
    settings.redis_url = (
        SecretStr(os.environ["TEST_REDIS_URL"]) if os.getenv("TEST_REDIS_URL") else None
    )
    base = create_engine(settings.url)
    schema = "test_" + uuid4().hex
    with base.begin() as c:
        c.execute(text(f"CREATE SCHEMA {schema}"))
    url = base.url.update_query_dict({"options": f"-csearch_path={schema}"})
    settings.database_url = type(settings.database_url or settings.postgres_password)(
        url.render_as_string(hide_password=False)
    )
    settings.storage_dir = tmp_path_factory.mktemp("media")
    from app.db import engine
    from app.main import app

    cfg = Config(str(root / "backend/alembic.ini"))
    try:
        command.upgrade(cfg, "head")
        command.check(cfg)
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
        yield app
    finally:
        engine.dispose()
        with base.begin() as c:
            c.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        base.dispose()


@pytest.fixture(scope="session")
def accounts(service):
    from app.accounts import provision

    data = []
    for name in ["owner", "other"]:
        secret = secrets.token_urlsafe(21)
        provision(name, secret)
        data.append({"username": name, "password": secret})
    return data


@pytest.fixture
def client(service):
    with TestClient(service) as c:
        yield c


def sign_in(c, account):
    res = c.post("/api/v1/auth/login", json=account)
    assert res.status_code == 200, res.text
    return {"Authorization": "Bearer " + res.json()["token"]}


@pytest.fixture
def auth(client, accounts):
    return sign_in(client, accounts[0])


@pytest.fixture(scope="session")
def clips(tmp_path_factory):
    folder = tmp_path_factory.mktemp("fixtures")

    def create(ext, source="sine=frequency=440:duration=1"):
        file = folder / f"{uuid4()}.{ext}"
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", source, str(file)],
            check=True,
        )
        return file

    return create

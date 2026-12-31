from datetime import timedelta
import os
import subprocess
import sys
from uuid import UUID

from test_api import create
from conftest import root


def test_independent_one_shot_retention_without_api(client, auth, clips):
    from app.config import settings
    from app.db import Database, now
    from app.models import Session
    from app.services.storage import media_path

    path = create(client, auth)
    assert (
        client.put(
            path + "/media?format=wav", headers=auth, content=clips("wav").read_bytes()
        ).status_code
        == 200
    )
    sid = UUID(path.rsplit("/", 1)[1])
    with Database.begin() as db:
        item = db.get(Session, sid)
        source = media_path(item.media.storage_key)
        item.retention_until = now() - timedelta(seconds=1)
    assert source.exists()
    assert client.get(path, headers=auth).status_code == 404
    # Separate process (no API maintenance used for this sweep).
    subprocess.run(
        [sys.executable, "-m", "app.retention", "--once"],
        cwd=root,
        env={
            **os.environ,
            "PYTHONPATH": str(root / "backend"),
            "DATABASE_URL": settings.url,
            "STORAGE_DIR": str(settings.media),
        },
        check=True,
        timeout=15,
    )
    assert not source.exists()
    with Database() as db:
        assert db.get(Session, sid) is None


def test_retention_timer_configuration():
    output = subprocess.check_output(
        ["bash", "infra/retention-service.sh", "print"], cwd=root, text=True
    )
    assert "OnCalendar=*:0/15" in output and "Persistent=true" in output
    assert "app.retention --once" in output and "UMask=0077" in output

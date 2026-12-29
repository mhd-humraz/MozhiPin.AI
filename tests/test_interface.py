"""Exercise the real built JS, TLS API and database together. Port 8443 must be free."""

import json
import os
import subprocess
import threading
import time

import pytest
import uvicorn
from conftest import root


@pytest.fixture
def tls(tmp_path):
    key = tmp_path / "key.pem"
    cert = tmp_path / "cert.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(key),
            "-out",
            str(cert),
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-days",
            "1",
        ],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    return str(key), str(cert)


@pytest.fixture
def https(service, tls):
    key, cert = tls
    config = uvicorn.Config(
        service,
        host="127.0.0.1",
        port=8443,
        access_log=False,
        ssl_keyfile=str(key),
        ssl_certfile=str(cert),
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        assert server.started, "Stop other services on 8443 before testing"
        yield cert
    finally:
        server.should_exit = True
        thread.join(5)


def test_workspace(https, accounts, clips):
    subprocess.run(
        ["node", "tests/ui.mjs", str(clips("wav"))],
        cwd=root / "extension",
        env={**os.environ, "NODE_EXTRA_CA_CERTS": str(https)},
        input=json.dumps(accounts[0]),
        text=True,
        timeout=60,
        check=True,
    )


def test_process_restart(service, accounts, clips, tls):
    """Use two distinct Uvicorn processes, sharing only the isolated database and media."""
    import ssl
    import sys
    import urllib.request
    from contextlib import contextmanager
    from uuid import uuid4

    from app.config import settings

    key, cert = tls
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=cert)),
    )
    url = "https://127.0.0.1:18443/api/v1"

    def call(path, method="GET", body=None, headers=None):
        headers = dict(headers or {})
        if isinstance(body, dict):
            body = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        with opener.open(
            urllib.request.Request(
                url + path, data=body, method=method, headers=headers
            ),
            timeout=10,
        ) as res:
            return json.load(res)

    @contextmanager
    def running():
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--app-dir",
                "backend",
                "--host",
                "127.0.0.1",
                "--port",
                "18443",
                "--no-access-log",
                "--ssl-keyfile",
                key,
                "--ssl-certfile",
                cert,
            ],
            cwd=root,
            env={
                **os.environ,
                "STORAGE_DIR": str(settings.media),
                "DATABASE_URL": settings.url,
            },
        )
        try:
            for _ in range(200):
                if proc.poll() is not None:
                    raise RuntimeError("API stopped")
                try:
                    if call("/health")["status"] == "ok":
                        break
                except OSError:
                    time.sleep(0.05)
            else:
                raise RuntimeError("Startup timed out")
            yield
        finally:
            proc.terminate()
            proc.wait(timeout=10)

    with running():
        login = call("/auth/login", "POST", accounts[0])
        headers = {"Authorization": "Bearer " + login["token"]}
        item = call(
            "/sessions",
            "POST",
            dict(
                title="Persistence",
                mode="meeting",
                language="auto",
                time_zone="UTC",
                recorded_at="2026-10-18T11:00",
                consent=True,
                notice_version="1",
            ),
            headers | {"Idempotency-Key": str(uuid4())},
        )
        path = "/sessions/" + item["id"]
        call(path + "/media?format=mp3", "PUT", clips("mp3").read_bytes(), headers)
    with running():
        assert any(
            row["id"] == item["id"] and row["media"]["validated"]
            for row in call("/sessions", headers=headers)
        )
        call(path, "DELETE", headers=headers)

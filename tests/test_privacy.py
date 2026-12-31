import json
import logging
from test_api import create
from conftest import root


def test_extension_manifest_restricts_permissions():
    manifest = json.loads((root / "extension/public/manifest.json").read_text())
    assert manifest["manifest_version"] == 3
    assert set(manifest["permissions"]) == {
        "storage",
        "activeTab",
        "tabCapture",
        "offscreen",
        "alarms",
    }
    assert manifest["host_permissions"] == ["https://127.0.0.1/*"]
    assert (
        "content_scripts" not in manifest and "externally_connectable" not in manifest
    )
    policy = manifest["content_security_policy"]["extension_pages"]
    assert (
        "script-src 'self'" in policy and "connect-src https://127.0.0.1:8443" in policy
    )
    assert "unsafe-eval" not in policy and "unsafe-inline" not in policy


def test_diagnostic_exception_does_not_log_private_media(
    client, auth, clips, monkeypatch, caplog
):
    from app.routes import sessions

    private = "fictional private transcript unique token"
    path = create(client, auth, title=private)

    def fail(*args):
        raise RuntimeError(private)

    monkeypatch.setattr(sessions, "inspect_media", fail)
    with caplog.at_level(logging.ERROR, logger="mozhipin"):
        result = client.put(
            path + "/media?format=wav", headers=auth, content=clips("wav").read_bytes()
        )
    assert result.status_code == 500
    assert private not in caplog.text and private not in result.text
    assert auth["Authorization"] not in caplog.text
    assert "RuntimeError" in caplog.text
    client.delete(path, headers=auth)

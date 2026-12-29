"""Optional native MV3 smoke check using a temporary Chromium profile."""

import base64
import hashlib
import json
import os
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

dist = Path(__file__).resolve().parents[1] / "extension" / "dist"
manifest = json.loads((dist / "manifest.json").read_text())
hex_id = hashlib.sha256(base64.b64decode(manifest["key"])).hexdigest()[:32]
extension_id = "".join(chr(97 + int(n, 16)) for n in hex_id)
origin = "chrome-extension://" + extension_id + "/"
with tempfile.TemporaryDirectory() as profile, sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        profile,
        channel="chromium",
        executable_path=os.getenv("CHROMIUM"),
        headless=True,
        args=[f"--disable-extensions-except={dist}", f"--load-extension={dist}"],
    )
    try:
        page = context.new_page()
        page.goto(origin + "popup.html")
        expect(
            page.get_by_text("Tab recording unavailable until Phase 2")
        ).to_be_visible()
        with context.expect_page(timeout=8000) as new_page:
            page.get_by_text("Open workspace").click()
        workspace = new_page.value
        expect(workspace.get_by_label("Username")).to_be_visible()
        assert workspace.url == origin + "workspace.html#dashboard"
        print(
            "MV3 service worker, popup and workspace loaded in", context.browser.version
        )
    finally:
        context.close()

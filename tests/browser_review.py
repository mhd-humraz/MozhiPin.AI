"""Opt-in Chromium UI with the real API and DB, fixture speech, model, storage and transport."""

import os
import re
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
from test_review import generate

pytest_plugins = ["test_review"]

DIST = Path(__file__).parents[1] / "extension/dist"


def test_review_browser(client, auth, session, tmp_path):
    path = session()
    r = generate(client, auth, path)

    def serve(route):
        req = route.request
        url = urlsplit(req.url)
        if url.hostname != "127.0.0.1":
            return route.abort()
        if url.path.startswith("/api/v1/"):
            response = client.request(
                req.method,
                url.path + ("?" + url.query if url.query else ""),
                headers={
                    k: v
                    for k, v in req.headers.items()
                    if k in ("authorization", "idempotency-key", "content-type")
                },
                content=req.post_data_buffer,
            )
            return route.fulfill(
                status=response.status_code,
                body=response.content,
                content_type=response.headers.get(
                    "content-type", "application/octet-stream"
                ),
            )
        file = (DIST / url.path.lstrip("/")).resolve()
        if file.is_relative_to(DIST.resolve()) and file.is_file():
            return route.fulfill(path=file)
        route.abort()

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(
            viewport={"width": 1420, "height": 960}, accept_downloads=True
        )
        page.set_default_timeout(5000)
        page.route("**/*", serve)
        page.add_init_script(
            """window.chrome={...window.chrome,storage:{local:{get:async()=>({})},session:{get:async()=>({login:{token:'%s',expires_at:new Date(Date.now()+60000).toISOString()}})},onChanged:{addListener(){},removeListener(){}}}}"""
            % auth["Authorization"].split()[1]
        )
        page.goto("https://127.0.0.1:8443/workspace.html#session/" + r["session_id"])
        expect(page.get_by_text("Lecture notes", exact=True)).to_be_visible()
        page.evaluate("document.fonts.ready")
        page.screenshot(path=tmp_path / "review.png")
        page.locator(".claimBody").first.click()
        expect(page.locator(".turn.cited")).to_have_count(2)
        page.get_by_role("button", name=re.compile("Tasks")).first.click()
        page.locator(".sourceChip").last.click()
        expect(page.locator("blockquote")).to_contain_text("Next Monday")
        page.get_by_role("button", name="Confirm date").click()
        expect(page.get_by_text("Confirmed due · 2027-01-04")).to_be_visible()
        page.get_by_role("button", name="Approve", exact=True).click()
        expect(page.get_by_role("button", name="Start work")).to_be_visible()
        page.get_by_role("button", name="Notes", exact=True).click()
        page.get_by_label("My notes").fill("സ്വകാര്യ കുറിപ്പ്")
        page.get_by_role("button", name="Save notes").click()
        expect(page.get_by_text("Notes saved", exact=False)).to_be_visible()
        page.get_by_role("button", name="Export", exact=True).click()
        expect(page.get_by_text("Approved tasks · 1", exact=False)).to_be_visible()
        for fmt in ("PDF", "DOCX"):
            with page.expect_download() as event:
                page.get_by_role("button", name=fmt).click()
            assert event.value.path().stat().st_size > 500
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.set_viewport_size({"width": 1420, "height": 960})
        page.get_by_role("link", name="Action items").click()
        page.get_by_label("Search tasks").fill("normalization")
        expect(page.locator(".claimBody")).to_contain_text(
            "Submit database normalization assignment"
        )
        page.get_by_label("Filter status").select_option("pending")
        expect(page.get_by_text("No matching tasks.", exact=False)).to_be_visible()
        browser.close()

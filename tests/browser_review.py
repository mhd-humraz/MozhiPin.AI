"""Opt-in Chromium UI with the real API and DB, fixture speech, model, storage and transport."""

import os
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
from test_review import generate

pytest_plugins = ["test_review"]

DIST = Path(__file__).parents[1] / "extension/dist"


def setup_page(page, client, auth):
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

    page.set_default_timeout(5000)
    page.route("**/*", serve)
    # Fixture extension transport/storage; real Chromium rendering, API and DB.
    account = client.get("/api/v1/auth/me", headers=auth).json()
    login = dict(
        token=auth["Authorization"].split()[1],
        account=account,
        expires_at="2099-01-01T00:00:00Z",
    )
    page.add_init_script("""(() => {
            const listeners = new Set();
            const local = {}, session = {login: %s};
            session.login.expires_at = new Date(Date.now() + 3600000).toISOString();
            function area(data, name) { return {
                get: async key => typeof key === 'string' ? {[key]:data[key]} : {...data},
                set: async values => { Object.assign(data, values); for (const listener of listeners) listener({}, name); },
                remove: async key => { delete data[key]; for (const listener of listeners) listener({}, name); }
            }; }
            window.chrome={...window.chrome,storage:{local:area(local,'local'),
                session:area(session,'session'),onChanged:{addListener:listener=>listeners.add(listener),
                removeListener:listener=>listeners.delete(listener)}}};
        })()""" % json.dumps(login))


def test_review_browser(client, auth, session, tmp_path):
    path = session()
    r = generate(client, auth, path)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(
            viewport={"width": 1420, "height": 960}, accept_downloads=True
        )
        setup_page(page, client, auth)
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
        for width, height in [(710, 480), (390, 844), (320, 640)]:
            page.set_viewport_size({"width": width, "height": height})
            assert page.evaluate(
                "document.documentElement.scrollWidth<=innerWidth"
            ), width
        opener = page.get_by_role("button", name="Open menu")
        opener.focus()
        page.keyboard.press("Enter")
        menu = page.get_by_role("dialog", name="Workspace navigation")
        expect(menu).to_be_visible()
        expect(menu.get_by_role("button", name="Close menu")).to_be_focused()
        page.keyboard.press("Shift+Tab")
        expect(menu.get_by_role("button", name="Sign out")).to_be_focused()
        page.keyboard.press("Tab")
        expect(menu.get_by_role("button", name="Close menu")).to_be_focused()
        page.keyboard.press("Escape")
        expect(opener).to_be_focused()
        page.locator(".skipLink").focus()
        page.keyboard.press("Enter")
        expect(page.locator("main")).to_be_focused()
        page.get_by_role("button", name="Switch theme").click()
        expect(page.locator("html")).to_have_class(re.compile("dark"))
        expect(opener).to_have_css("color", "rgb(243, 246, 254)")
        copy = page.get_by_role("button", name="Copy transcript")
        expect(copy).to_have_css("color", "rgb(243, 246, 254)")
        expect(copy).to_have_css("background-color", "rgb(24, 35, 56)")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(path=tmp_path / "mobile-dark.png")
        page.set_viewport_size({"width": 1420, "height": 960})
        page.get_by_role("link", name="Action items").click()
        expect(page.locator("main")).to_be_focused()
        page.get_by_label("Search tasks").fill("normalization")
        expect(page.locator(".claimBody")).to_contain_text(
            "Submit database normalization assignment"
        )
        page.get_by_label("Filter status").select_option("pending")
        expect(page.get_by_text("No matching tasks.", exact=False)).to_be_visible()
        page.get_by_role("link", name="Session history").click()
        page.locator(f'a[href="#session/{r["session_id"]}"]').click()
        expect(page.get_by_text("Lecture notes", exact=True)).to_be_visible()
        page.locator(".turn").nth(1).get_by_role(
            "button", name=re.compile("Edit at")
        ).click()
        page.get_by_label("Transcript text").fill(
            "Next Tuesday assignment submit cheyyanam."
        )
        page.get_by_role("button", name="Save revision").click()
        expect(page.get_by_text("Saved a new revision.", exact=True)).to_be_visible()
        expect(
            page.locator(".reviewTitle").get_by_text(
                "REVISION 1 · ACADEMIC", exact=True
            )
        ).to_be_visible()
        latest = client.get(path + "/review", headers=auth).json()
        assert latest["revision_id"] != r["revision_id"] and not latest["outputs"]
        page.get_by_role("button", name="Delete session").click()
        dialog = page.get_by_role("dialog", name="Delete this session?")
        expect(dialog).to_be_visible()
        expect(dialog.get_by_role("button", name="Cancel")).to_be_focused()
        page.keyboard.press("Escape")
        expect(dialog).not_to_be_visible()
        page.get_by_role("button", name="Delete session").click()
        dialog.get_by_role("button", name="Delete permanently").click()
        expect(page.get_by_role("heading", name="Session history")).to_be_visible()
        assert client.get(path, headers=auth).status_code == 404
        browser.close()


def test_thirty_distinct_citation_seeks(client, auth, clips, monkeypatch):
    from test_api import create
    from test_phase2 import start
    from app.worker import transcribe
    from app.services import speech
    from app.services.ollama import Ollama, Pick

    path = create(client, auth, title="Fictional timestamp verification")
    try:
        source = clips("wav", "sine=frequency=440:duration=35")
        assert (
            client.put(
                path + "/media?format=wav", headers=auth, content=source.read_bytes()
            ).status_code
            == 200
        )
        monkeypatch.setattr(speech, "windows", lambda pcm: [(0, len(pcm))])
        monkeypatch.setattr(speech, "choose_device", lambda: "cpu")
        monkeypatch.setattr(
            speech,
            "recognize",
            lambda *args: [
                dict(
                    start_ms=(i + 1) * 1000,
                    end_ms=(i + 1) * 1000 + 800,
                    speaker="Unknown",
                    text=f"Fictional topic number {i+1}.",
                    uncertain=False,
                )
                for i in range(30)
            ],
        )
        monkeypatch.setattr(
            Ollama,
            "extract",
            lambda self, mode, lines: [
                Pick(source=line["id"], kind="topic", important=False) for line in lines
            ],
        )
        transcribe(start(client, auth, path).split("/")[-1])
        review = generate(client, auth, path)
        outputs = [o for o in review["outputs"] if o["kind"] == "topic"]
        assert len(outputs) == 30
        assert len({o["sources"][0]["id"] for o in outputs}) == 30
        transcript = client.get(path + "/transcript", headers=auth).json()
        assert transcript["revision_id"] == review["revision_id"]
        ids = {s["id"] for s in transcript["segments"]}
        errors = []
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 1420, "height": 960})
            setup_page(page, client, auth)
            page.goto(
                "https://127.0.0.1:8443/workspace.html#session/" + review["session_id"]
            )
            expect(page.get_by_text("Lecture notes", exact=True)).to_be_visible()
            page.wait_for_function("document.querySelector('audio')?.readyState >= 1")
            for output in outputs:
                ref = output["sources"][0]
                assert ref["id"] in ids
                card = page.locator(f'[data-output-id="{output["id"]}"]')
                expect(card.locator(".claimBody")).to_have_text(output["content"])
                card.locator(f'[data-source-id="{ref["id"]}"]').click()
                expect(page.locator(".turn.cited")).to_have_count(1)
                expect(page.locator("#segment-" + ref["id"])).to_have_class(
                    re.compile("cited")
                )
                target = ref["start_ms"] / 1000
                page.wait_for_function(
                    "(t) => { const a=document.querySelector('audio'); return !a.seeking && Math.abs(a.currentTime-t)<=1; }",
                    arg=target,
                )
                actual = page.evaluate(
                    "() => {const a=document.querySelector('audio'); a.pause(); return a.currentTime;}"
                )
                errors.append(abs(actual - target))
                assert errors[-1] <= 1
            browser.close()
        print(
            f"Fixture Chromium citation seeks: {len(errors)}/30, maximum absolute error {max(errors):.6f} seconds."
        )
    finally:
        client.delete(path, headers=auth)

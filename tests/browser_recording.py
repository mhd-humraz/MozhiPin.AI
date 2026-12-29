"""Assisted, native MV3 test on a desktop. A real toolbar gesture grants activeTab."""

import base64
import hashlib
import json
import os
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

dist = Path(__file__).resolve().parents[1] / "extension" / "dist"
manifest = json.loads((dist / "manifest.json").read_text())
hex_id = hashlib.sha256(base64.b64decode(manifest["key"])).hexdigest()[:32]
eid = "".join(chr(97 + int(n, 16)) for n in hex_id)
origin = "chrome-extension://" + eid + "/"


class Tone(BaseHTTPRequestHandler):
    def do_GET(self):
        hz = 440 if self.path == "/A" else 880
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(
            f"""<!doctype html><title>Test tone {hz}</title>
        <button onclick="const c=new AudioContext(),o=c.createOscillator(),g=c.createGain();
        g.gain.value=.03;o.frequency.value={hz};o.connect(g).connect(c.destination);
        o.start();this.disabled=true">Play {hz} Hz</button>""".encode()
        )


def status(controller):
    reply = controller.evaluate(
        "chrome.runtime.sendMessage({target:'worker',op:'status'})"
    )
    assert not reply.get("error"), reply.get("error")
    return reply.get("data")


with (
    ThreadingHTTPServer(("127.0.0.1", 0), Tone) as http,
    tempfile.TemporaryDirectory() as profile,
    sync_playwright() as p,
):
    threading.Thread(target=http.serve_forever, daemon=True).start()
    context = p.chromium.launch_persistent_context(
        profile,
        channel="chromium",
        executable_path=os.getenv("CHROMIUM"),
        headless=False,
        args=[f"--disable-extensions-except={dist}", f"--load-extension={dist}"],
    )
    try:
        ui = context.new_page()
        ui.goto(origin + "workspace.html")
        input(
            "Sign in with a test account and pin MozhiPin AI. Then press Enter here. "
        )
        pages = []
        for name in "BA":
            page = context.new_page()
            page.goto(f"http://127.0.0.1:{http.server.server_port}/" + name)
            page.get_by_role("button").click()
            pages.append(page)
        b, a = pages
        input(
            "In tab A (440 Hz), invoke the extension, consent, start recording and close the popup. Confirm both tones are audible, then press Enter. "
        )
        first = status(ui)
        assert first["state"] == "recording" and "440" in first["title"]
        b.bring_to_front()
        time.sleep(3)
        again = status(ui)
        assert again["id"] == first["id"] and again["elapsed"] > first["elapsed"]
        assert ui.evaluate("chrome.action.getBadgeText({})") == "REC"
        a.close()
        for _ in range(40):
            result = status(ui)
            if result and result["state"] == "incomplete":
                break
            time.sleep(0.25)
        assert result["state"] == "incomplete" and result["bytes"] > 0
        assert ui.evaluate("chrome.action.getBadgeText({})") == ""
        ui.goto(origin + "workspace.html#preview")
        ui.get_by_text("Process incomplete recording").wait_for()
        # Decode the recovered WebM and compare spectral power in the two tone bands.
        tones = ui.evaluate("""async () => {
          const ctx=new AudioContext();
          const data=await (await fetch(document.querySelector('audio').src)).arrayBuffer();
          const decoded=await ctx.decodeAudioData(data);
          const x=decoded.getChannelData(0), rate=decoded.sampleRate;
          const power=f=>{
            let s=0,c=0;
            for(let i=0;i<Math.min(x.length,rate);i++){
              const a=2*Math.PI*f*i/rate; s+=x[i]*Math.sin(a);c+=x[i]*Math.cos(a)
            }
            return s*s+c*c;
          }
          await ctx.close();return [power(440),power(880)];
        }""")
        assert tones[0] > 10 * tones[1] and tones[0] > 0
        print(
            "Passed source isolation, popup closure, tab switching, interruption and badge cleanup",
            context.browser.version,
        )
    finally:
        context.close()
        http.shutdown()

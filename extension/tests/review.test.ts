import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import React from "react";
import { watch } from "../src/api/jobs";
const { window } = new JSDOM("<main></main>", {
  url: "https://127.0.0.1:8443",
  pretendToBeVisual: true,
});
globalThis.window = window;
for (const key of [
  "document",
  "HTMLElement",
  "Element",
  "Node",
  "MutationObserver",
  "getComputedStyle",
])
  globalThis[key] = window[key];
const { createRoot } = await import("react-dom/client");
const { screen, fireEvent, waitFor } = await import("@testing-library/dom");
const { Processing } = await import("../src/components/Processing");
const click = (name) => fireEvent.click(screen.getByRole("button", { name }));
test("authenticated playback, seeking, active highlighting, editing, search and historical review", async () => {
  let current = 0,
    played = false,
    copied = "";
  const before = {
    id: "s0",
    source_id: "source",
    start_ms: 4000,
    end_ms: 6000,
    speaker: "Unknown",
    text: "നമസ്കാരം",
    original: "നമസ്കാരം",
    uncertain: true,
    recognition: { language: "ml", model: "test" },
  };
  const versions = [before];
  Object.defineProperty(navigator, "clipboard", {
    value: {
      writeText: async (text) => {
        copied = text;
      },
    },
  });
  window.HTMLMediaElement.prototype.play = async () => {
    played = true;
  };
  globalThis.fetch = async (url, opts) => {
    assert.equal(opts.headers.Authorization, "Bearer credential");
    if (url.endsWith("/audio"))
      return new Response(new Uint8Array([1, 2, 3]), {
        headers: { "Content-Type": "audio/wav" },
      });
    if (url.endsWith("/job"))
      return Response.json({ id: "job", state: "completed" });
    if (opts.method === "PATCH") {
      const body = JSON.parse(opts.body);
      assert.equal(body.expected_revision, "r0");
      current = 1;
      versions.push({
        ...before,
        id: "s1",
        text: body.text,
        speaker: body.speaker,
      });
      return Response.json({ number: 1 });
    }
    const selected = url.endsWith("revision=r0") ? 0 : current;
    return Response.json({
      number: selected,
      revision_id: "r" + selected,
      history: versions
        .map((_, number) => ({
          id: "r" + number,
          number,
          created_at: new Date().toISOString(),
        }))
        .reverse(),
      segments: [versions[selected]],
    });
  };
  const root = createRoot(document.querySelector("main"));
  root.render(
    React.createElement(Processing, {
      path: "/sessions/session",
      token: "credential",
      interrupted: false,
    }),
  );
  await screen.findByText("നമസ്കാരം");
  await waitFor(() => assert(document.querySelector("audio").src));
  click("Seek to 00:04");
  assert.equal(document.querySelector("audio").currentTime, 4);
  assert(played);
  await waitFor(() => assert(document.querySelector(".speaking")));
  fireEvent.change(screen.getByLabelText("Playback speed"), {
    target: { value: "1.5" },
  });
  assert.equal(document.querySelector("audio").playbackRate, 1.5);
  click("Edit at 00:04");
  await screen.findByLabelText("Speaker");
  fireEvent.change(screen.getByLabelText("Speaker"), {
    target: { value: "Lecturer" },
  });
  fireEvent.change(screen.getByLabelText("Transcript text"), {
    target: { value: "മലയാളം" },
  });
  click("Save revision");
  await screen.findByText("Saved a new revision.");
  await screen.findByText("മലയാളം");
  click("Copy transcript");
  assert.match(copied, /Lecturer: മലയാളം/);
  fireEvent.click(screen.getByLabelText("Compare original"));
  await screen.findByText("Original · നമസ്കാരം");
  const filter = screen.getByLabelText("Search transcript");
  fireEvent.change(filter, { target: { value: "absent" } });
  await screen.findByText("No matching segments.");
  fireEvent.change(filter, { target: { value: "" } });
  fireEvent.change(screen.getByLabelText("Revision history"), {
    target: { value: "r0" },
  });
  await screen.findByText("നമസ്കാരം");
  await waitFor(() => assert(!screen.queryByLabelText("Edit at 00:04")));
  root.unmount();
});
test("failed event stream falls back to authenticated job polling", async () => {
  const attempts = [];
  globalThis.fetch = async (url, opts) => {
    attempts.push(url);
    assert.equal(opts.headers.Authorization, "Bearer credential");
    if (url.endsWith("events")) throw Error("disconnected");
    return Response.json({ id: "job", state: "completed" });
  };
  const result = await new Promise((resolve) =>
    watch("job", "credential", resolve, () => {}),
  );
  assert.equal(result.state, "completed");
  assert.equal(attempts.length, 2);
});

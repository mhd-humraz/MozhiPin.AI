// Run the shipped MV3 worker against the real recorder and a deterministic Chrome API harness.
import test from "node:test";
import assert from "node:assert/strict";
import "fake-indexeddb/auto";
import {
  clearDraft,
  draft,
  createDraft,
  recover,
  readAudio,
  saveDraft,
  expireDrafts,
} from "../src/capture/store";
import { transfer } from "../src/capture/transfer";
let tab = { id: 31, url: "https://lecture.example/class", title: "Lecture" };
let login = {
  account: { id: "owner", retention_days: 30 },
  token: crypto.randomUUID(),
  expires_at: new Date(Date.now() + 3599000).toISOString(),
};
let badge = "",
  offscreen = false,
  requested = 0,
  stopped = 0,
  connected = 0,
  denied = false;
let worker, off, removed, updated, storage, listener, recorder;
const send = async (message) =>
  new Promise((resolve) => {
    const handler = message.target === "offscreen" ? off : worker;
    handler(message, { id: "test" }, resolve);
  });
const command = (op, values = {}) => send({ target: "worker", op, ...values });
const start = () =>
  command("start", {
    tabId: 31,
    url: "https://lecture.example/class",
    owner: "owner",
    mode: "academic",
    language: "mixed",
    consent: true,
  });
const register = (set) => ({ addListener: set });
globalThis.chrome = {
  runtime: {
    id: "test",
    ContextType: { OFFSCREEN_DOCUMENT: "OFFSCREEN_DOCUMENT" },
    getURL: (p) => p,
    getContexts: async () => (offscreen ? [{}] : []),
    onMessage: register((fn) => (listener = fn)),
    sendMessage: send,
  },
  tabs: {
    query: async () => [tab],
    onRemoved: register((fn) => (removed = fn)),
    onUpdated: register((fn) => (updated = fn)),
  },
  action: {
    setBadgeText: async ({ text }) => {
      badge = text;
    },
    setBadgeBackgroundColor: async () => {},
  },
  offscreen: {
    Reason: { USER_MEDIA: "USER_MEDIA" },
    createDocument: async () => {
      offscreen = true;
    },
    closeDocument: async () => {
      offscreen = false;
    },
  },
  alarms: { create: async () => {}, onAlarm: register(() => {}) },
  storage: {
    session: { get: async () => ({ login }) },
    onChanged: register((fn) => (storage = fn)),
  },
  tabCapture: {
    getMediaStreamId: async ({ targetTabId }) => {
      if (denied) throw Error();
      requested = targetTabId;
      return "selected";
    },
  },
};
globalThis.fetch = async () => Response.json(login.account);
Object.defineProperty(navigator, "mediaDevices", {
  value: {
    getUserMedia: async (c) => {
      assert.equal(c.video, false);
      assert.equal(c.audio.mandatory.chromeMediaSource, "tab");
      assert.equal(c.audio.mandatory.chromeMediaSourceId, "selected");
      const track = {
        readyState: "live",
        stop() {
          if (track.readyState === "live") stopped++;
          track.readyState = "ended";
        },
      };
      return {
        getAudioTracks: () => [track],
        getTracks: () => [track],
        addEventListener() {},
      };
    },
  },
});
globalThis.AudioContext = class {
  destination = {};
  createMediaStreamSource() {
    return {
      connect: (to) => {
        if (to === this.destination) connected++;
      },
    };
  }
  createAnalyser() {
    return {
      getByteTimeDomainData(buffer) {
        buffer.fill(150);
      },
    };
  }
  async resume() {}
  async close() {
    this.state = "closed";
  }
};
globalThis.MediaRecorder = class {
  constructor() {
    recorder = this;
  }
  start() {
    this.state = "recording";
  }
  emit(value) {
    this.ondataavailable({ data: new Blob([value]) });
  }
  stop() {
    this.state = "inactive";
    queueMicrotask(() => {
      this.emit("last");
      this.onstop();
    });
  }
};
async function restart() {
  await import("../dist/worker.js?restart=" + crypto.randomUUID());
  worker = listener;
}
await import("../src/capture/offscreen");
off = listener;
await restart();

test("denial, missing consent and stale selected tab never start a stream", async () => {
  assert.match((await command("start")).error, /permission/);
  tab.id = 22;
  assert.match((await start()).error, /tab changed/);
  tab.id = 31;
  denied = true;
  assert.match((await start()).error, /denied/);
  denied = false;
  assert.equal(requested, 0);
  assert.equal(await draft("owner"), undefined);
});
test("popup closure, tab switching, worker restart, playback routing and ordered final chunk", async () => {
  const { data } = await start();
  assert.equal(data.tabId, 31);
  assert.equal(requested, 31);
  assert.equal(badge, "REC");
  assert.equal(connected, 1);
  recorder.emit("first");
  tab.id = 55;
  updated(55, { status: "loading" });
  await restart();
  const status = (await command("status")).data;
  assert.equal(status.id, data.id);
  assert.ok(status.level > 0);
  assert.equal(status.tabId, 31);
  assert.match((await start()).error, /already|in progress/i);
  const result = (await command("stop", { id: data.id })).data;
  assert.equal(result.state, "ready");
  assert.equal(stopped, 1);
  assert.equal(badge, "");
  assert.equal(await (await readAudio(result)).text(), "firstlast");
  await clearDraft(result);
  tab.id = 31;
});
test("navigation and closure mark incomplete and require review", async () => {
  for (const interrupt of [
    () => updated(31, { status: "loading" }),
    () => removed(31),
  ]) {
    const { data } = await start();
    recorder.emit("audio");
    interrupt();
    const result = (await command("status")).data;
    assert.equal(result.id, data.id);
    assert.equal(result.state, "incomplete");
    assert.equal(badge, "");
    await clearDraft(result);
  }
});
test("logout stops capture and restricts recovery to the owner", async () => {
  await start();
  recorder.emit("private");
  const user = login;
  login = null;
  storage({ login: {} }, "session");
  assert.equal((await command("status")).data, null);
  login = { ...user, account: { id: "other" } };
  assert.equal((await command("status")).data, null);
  login = user;
  const recovered = (await command("status")).data;
  assert.equal(recovered.state, "incomplete");
  await clearDraft(recovered);
});
test("discard removes all stored chunks", async () => {
  const { data } = await start();
  recorder.emit("unwanted");
  await command("discard", { id: data.id });
  assert.equal(await draft("owner"), undefined);
  assert.equal((await readAudio(data)).size, 0);
});
test("stale recording recovery and 24 hour expiry", async () => {
  const data = {
    owner: "owner",
    id: "restart",
    started: Date.now() - 86400010,
    state: "recording",
  };
  await createDraft(data);
  await saveDraft(data, { index: 0, blob: new Blob(["partial"]) });
  assert.equal((await recover("owner")).state, "incomplete");
  await expireDrafts();
  assert.equal(await draft("owner"), undefined);
  assert.equal((await readAudio(data)).size, 0);
});
test("lost upload receipt keeps local chunks and retries without reupload", async (t) => {
  const original = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = original;
  });
  const data = {
    id: crypto.randomUUID(),
    owner: "owner",
    state: "ready",
    title: "Title",
    started: Date.now(),
    host: "example.org",
  };
  const audio = new Blob(["recording"]);
  await createDraft(data);
  await saveDraft(data, { index: 0, blob: audio });
  let puts = 0,
    keys = [];
  globalThis.XMLHttpRequest = class {
    upload = {};
    open() {}
    setRequestHeader() {}
    send() {
      puts++;
      this.onerror();
    }
  };
  globalThis.fetch = async (url, options) => {
    if (url.endsWith("/sessions")) {
      keys.push(options.headers["Idempotency-Key"]);
      return Response.json({ id: "existing" });
    }
    return Response.json({ media: puts ? { validated: true } : null });
  };
  const save = () =>
    transfer(data, audio, login.token, () => {}, new AbortController().signal);
  await assert.rejects(save, /local service/);
  assert.equal((await readAudio(data)).size, audio.size);
  assert.equal(await save(), "existing");
  assert.deepEqual(keys, [data.id, data.id]);
  assert.equal(puts, 1);
  assert.equal((await readAudio(data)).size, 0);
});

test("automatic source loss waits for the last data event", async () => {
  await start();
  recorder.emit("prefix");
  recorder.state = "inactive";
  removed(31);
  setTimeout(() => {
    recorder.emit("suffix");
    recorder.onstop();
  }, 50);
  const { data } = await command("status");
  assert.equal(data.state, "incomplete");
  assert.equal(await (await readAudio(data)).text(), "prefixsuffix");
  await clearDraft(data);
});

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
import { transfer, discardTransfer } from "../src/capture/transfer";
let tab = { id: 31, url: "https://lecture.example/class", title: "Lecture" };
let login = {
  account: { id: "owner", username: "owner", retention_days: 30 },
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
    session: {
      get: async () => ({ login }),
      set: async (value) => {
        login = value.login;
      },
      remove: async () => {
        login = null;
      },
    },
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
globalThis.fetch = async (url) =>
  url.endsWith("/auth/recording-window")
    ? Response.json({
        account: login.account,
        expires_at: new Date(Date.now() + 65 * 60000).toISOString(),
      })
    : Response.json(login.account);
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
  login = {
    ...user,
    account: { id: "other", username: "other", retention_days: 30 },
  };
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
    if (url.endsWith("/auth/me")) return Response.json(login.account);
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
  assert.deepEqual(keys, [data.id]); // The persisted session ID avoids a second creation request.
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

test("discard reconciles a lost creation receipt before removing local audio", async (t) => {
  const oldFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = oldFetch;
  });
  const data = {
    owner: "owner",
    id: crypto.randomUUID(),
    started: Date.now(),
    title: "Lost receipt",
    state: "ready",
    submitted: true,
  };
  await createDraft(data);
  await saveDraft(data, { index: 0, blob: new Blob(["private"]) });
  const operations = [];
  let unavailable = true;
  globalThis.fetch = async (url, options) => {
    if (url.endsWith("/auth/me")) return Response.json({ id: "owner" });
    operations.push([options.method, options.headers["Idempotency-Key"], url]);
    if (options.method === "POST") return Response.json({ id: "existing" });
    if (unavailable) throw Error("network disconnected");
    return Response.json({ deleted: true });
  };
  await assert.rejects(discardTransfer(data, login.token), /local service/);
  assert.equal((await draft("owner")).session, "existing");
  assert.equal(await (await readAudio(data)).text(), "private");
  unavailable = false;
  await discardTransfer(data, login.token);
  assert.deepEqual(
    operations.map(([method]) => method),
    ["POST", "DELETE", "DELETE"],
  );
  assert.equal(operations[0][1], data.id);
  assert.equal(await draft("owner"), undefined);
});

test("wrong owner or aborted recording cannot create a session", async (t) => {
  const oldFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = oldFetch;
  });
  const data = {
    owner: "owner",
    id: crypto.randomUUID(),
    started: Date.now(),
    state: "ready",
  };
  await createDraft(data);
  let requests = 0;
  globalThis.fetch = async (url) => {
    requests++;
    assert.ok(url.endsWith("/auth/me"));
    return Response.json({ id: "other" });
  };
  await assert.rejects(
    transfer(
      data,
      new Blob(["audio"]),
      login.token,
      () => {},
      new AbortController().signal,
    ),
    /owner/,
  );
  const controller = new AbortController();
  controller.abort();
  await assert.rejects(
    transfer(
      data,
      new Blob(["audio"]),
      login.token,
      () => {},
      controller.signal,
    ),
    /cancelled/,
  );
  assert.equal(requests, 1);
  assert.equal((await draft("owner")).submitted, undefined);
  await clearDraft(data);
});

test("failed chunk transaction preserves committed audio and incomplete state", async () => {
  const { data } = await start();
  // Pretend the first chunk is committed, then force the Recorder's first
  // chunk insertion to violate the existing index. This simulates failed IDB
  // writes without depending on machine-specific browser storage quota.
  await saveDraft(
    { ...data, bytes: 4, elapsed: 1000 },
    {
      index: 0,
      blob: new Blob(["kept"]),
    },
  );
  recorder.emit("failed-chunk");
  let recovered;
  for (let i = 0; i < 20; i++) {
    await new Promise((resolve) => setTimeout(resolve, 20));
    recovered = await draft("owner");
    if (recovered?.state === "incomplete") break;
  }
  assert.equal(recovered?.state, "incomplete");
  assert.equal(recovered?.bytes, 4);
  assert.match(recovered?.reason, /storage/i);
  assert.equal(await (await readAudio(recovered)).text(), "kept");
  await clearDraft(recovered);
});

test("discard recognizes a backend deletion fence without recreating a session", async (t) => {
  const oldFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = oldFetch;
  });
  const data = {
    owner: "owner",
    id: crypto.randomUUID(),
    state: "ready",
    submitted: true,
    started: Date.now(),
  };
  await createDraft(data);
  await saveDraft(data, { index: 0, blob: new Blob(["private"]) });
  globalThis.fetch = async (url, options) => {
    if (url.endsWith("/auth/me")) return Response.json({ id: "owner" });
    assert.equal(options.method, "POST");
    return Response.json(
      { message: "This recording was deleted." },
      { status: 410 },
    );
  };
  await discardTransfer(data, login.token);
  assert.equal(await draft("owner"), undefined);
  assert.equal((await readAudio(data)).size, 0);
});

test("near-expiry login receives full recording window; 20 simulated popup status reads and release", async () => {
  login = { ...login, expires_at: new Date(Date.now() + 500).toISOString() };
  const { data } = await start();
  assert.equal(data.state, "recording");
  assert.ok(Date.parse(login.expires_at) - Date.now() > 3600000);
  await new Promise((resolve) => setTimeout(resolve, 600));
  recorder.emit("longer-recording");
  const durations = [];
  for (let i = 0; i < 20; i++) {
    const begin = performance.now();
    const response = await command("status");
    durations.push(performance.now() - begin);
    assert.equal(response.data.state, "recording");
  }
  assert.ok(durations.filter((d) => d <= 2000).length >= 19);
  const begin = performance.now();
  const previous = stopped;
  const result = await command("stop", { id: data.id });
  assert.equal(stopped, previous + 1);
  assert.ok(performance.now() - begin < 2000);
  assert.equal(result.data.state, "ready");
  await clearDraft(result.data);
});

test("rapid same-owner re-login stops the recording authorized by the old login", async () => {
  const { data } = await start();
  assert.equal(data.loginMarker, undefined);
  recorder.emit("before logout");
  login = {
    ...login,
    token: crypto.randomUUID(),
    expires_at: new Date(Date.now() + 3600000).toISOString(),
  };
  storage({ login: {} }, "session");
  const response = await command("status");
  assert.equal(response.data.state, "incomplete");
  assert.match(response.data.reason, /signed out/i);
  await clearDraft(response.data);
});

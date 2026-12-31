import { api, ApiError, type Login, type User } from "../api/client";
import { currentLogin, extendLogin } from "../api/session";
import { type Draft, draft, expireDrafts, recover } from "./store";

async function exists() {
  const contexts = await chrome.runtime.getContexts({
    contextTypes: [chrome.runtime.ContextType.OFFSCREEN_DOCUMENT],
    documentUrls: [chrome.runtime.getURL("offscreen.html")],
  });
  return contexts.length > 0;
}
async function send(op: string, params: object = {}) {
  const reply = await chrome.runtime.sendMessage({
    target: "offscreen",
    op,
    ...params,
  });
  if (reply?.error) throw Error(reply.error);
  return reply?.data as (Draft & { level: number; loginMarker: string }) | null;
}
async function marker(token: string) {
  return Array.from(
    new Uint8Array(
      await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token)),
    ),
    (b) => b.toString(16).padStart(2, "0"),
  ).join("");
}
function publicStatus(value: Awaited<ReturnType<typeof send>>) {
  if (!value) return null;
  const { loginMarker, ...status } = value;
  return status;
}
async function live() {
  return (await exists()) ? send("status") : null;
}
async function badge(on: boolean) {
  if (on) await chrome.action.setBadgeBackgroundColor({ color: "#C4324A" });
  await chrome.action.setBadgeText({ text: on ? "REC" : "" });
}
async function login() {
  const auth = await currentLogin();
  return auth && Date.parse(auth.expires_at) > Date.now() ? auth : null;
}
async function source(id: number, url: string) {
  const [tab] = await chrome.tabs.query({
    active: true,
    lastFocusedWindow: true,
  });
  if (
    tab?.id !== id ||
    !tab.url ||
    tab.url !== url ||
    tab.pendingUrl ||
    !/^https?:/.test(url)
  )
    throw Error(
      "The selected tab changed or cannot be recorded. Reopen the popup on the source tab.",
    );
  return tab;
}
async function start(message: any, auth: Login) {
  if (message.consent !== true)
    throw Error("Confirm recording permission first.");
  const confirmed = Date.now();
  const user = await api<User>("/auth/me", auth.token);
  if (user.id !== auth.account.id || message.owner !== user.id)
    throw Error("Account changed. Reopen the popup.");
  if (await draft(user.id))
    throw Error("Review your previous recording first.");
  await source(message.tabId, message.url);
  // Reserve a full capture window only on the explicit consented Start action.
  const grant = await api<Omit<Login, "token">>(
    "/auth/recording-window",
    auth.token,
    "POST",
  );
  const extended = { ...grant, token: auth.token };
  if (
    grant.account.id !== user.id ||
    Date.parse(grant.expires_at) < Date.now() + 3600000 ||
    !(await extendLogin(extended))
  )
    throw Error("Sign in again before starting a full recording.");
  await source(message.tabId, message.url);
  if (!(await exists()))
    await chrome.offscreen.createDocument({
      url: "offscreen.html",
      reasons: [chrome.offscreen.Reason.USER_MEDIA],
      justification:
        "Keep recording and monitoring the selected tab while the popup is closed.",
    });
  const tab = await source(message.tabId, message.url);
  let streamId: string;
  try {
    streamId = await chrome.tabCapture.getMediaStreamId({
      targetTabId: tab.id,
    });
  } catch {
    throw Error(
      "Chrome denied tab capture. Invoke the toolbar icon on a permitted tab or import a file.",
    );
  }
  await source(message.tabId, message.url);
  if ((await login())?.token !== auth.token)
    throw Error("Sign in again before recording.");
  const data: Draft = {
    id: crypto.randomUUID(),
    owner: user.id,
    tabId: message.tabId,
    host: new URL(message.url).hostname.replace(/[\[\]]/g, ""),
    title: (tab.title || "Tab recording").trim().slice(0, 160),
    mode: message.mode,
    language: message.language,
    zone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
    started: Date.now(),
    confirmed,
    days: user.retention_days,
    elapsed: 0,
    bytes: 0,
    state: "recording",
  };
  const result = await send("start", {
    streamId,
    data,
    expires: Date.parse(extended.expires_at),
    loginMarker: await marker(auth.token),
  });
  await badge(true);
  return publicStatus(result);
}
async function handle(m: any) {
  let auth = await login();
  const active = await live();
  if (m.op === "verify" && auth && active) {
    try {
      await api<User>("/auth/me", auth.token);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) auth = null;
      // Offline capture continues only until its already-authorized deadline.
    }
    auth = await login();
  }
  if (m.op === "ended" || m.op === "wake") {
    await badge(!!active);
    if (!active && (await exists())) await chrome.offscreen.closeDocument();
    await expireDrafts();
  }
  if (active) {
    if (
      !auth ||
      active.owner !== auth.account.id ||
      active.loginMarker !== (await marker(auth.token))
    )
      await send("stop", {
        id: active.id,
        reason: "Signed out. Sign in as the owner to review.",
      });
    else if (m.op === "interrupted" && m.tabId === active.tabId)
      await send("stop", {
        id: active.id,
        reason: "The source tab closed or navigated.",
      });
    else if (m.op === "start") throw Error("Another recording is in progress.");
    else if (m.op === "stop" || m.op === "discard") {
      if (m.id !== active.id) throw Error("The active recording changed.");
      await send(m.op, { id: active.id });
    } else return publicStatus(active);
    await badge(false);
  }
  if (!auth) return null;
  if (m.op === "start") {
    try {
      return await start(m, auth);
    } catch (error) {
      if ((await exists()) && !(await live()))
        await chrome.offscreen.closeDocument();
      throw error;
    }
  }
  return (await recover(auth.account.id)) ?? null;
}
// Serialize commands so two popups cannot race a tab switch or simultaneous Start.
let queue = Promise.resolve();
function submit(message: object) {
  const result = queue.then(() => handle(message));
  queue = result.then(
    () => {},
    () => {},
  );
  return result;
}
chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (sender.id !== chrome.runtime.id) return;
  if (["dashboard", "import", "settings", "preview"].includes(message.page)) {
    chrome.tabs
      .create({ url: chrome.runtime.getURL("workspace.html#" + message.page) })
      .then(
        () => reply(true),
        () => reply(false),
      );
    return true;
  }
  if (message.target !== "worker") return;
  submit(message).then(
    (data) => reply({ data }),
    (e) => reply({ error: e.message }),
  );
  return true;
});
chrome.tabs.onRemoved.addListener(
  (tabId) => void submit({ op: "interrupted", tabId }),
);
chrome.tabs.onUpdated.addListener((tabId, change) => {
  if (change.status === "loading" || change.url)
    void submit({ op: "interrupted", tabId });
});
chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "session" && changes.login) void submit({ op: "wake" });
});
chrome.alarms.onAlarm.addListener((a) => {
  if (a.name === "expire") void submit({ op: "wake" });
  if (a.name === "verify") void submit({ op: "verify" });
});
void chrome.alarms.create("expire", { periodInMinutes: 15 });
void chrome.alarms.create("verify", { periodInMinutes: 1 });
void submit({ op: "wake" });

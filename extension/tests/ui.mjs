// JSDOM supplies the DOM. The only simulated application dependencies are Chrome
// extension APIs. Requests use the live test server with an ephemeral certificate.
import "fake-indexeddb/auto";
import { JSDOM } from "jsdom";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
const credentials = JSON.parse(readFileSync(0, "utf8"));
const manifest = JSON.parse(readFileSync("dist/manifest.json", "utf8"));
const id = createHash("sha256")
  .update(Buffer.from(manifest.key, "base64"))
  .digest("hex")
  .slice(0, 32)
  .split("")
  .map((n) => String.fromCharCode(parseInt(n, 16) + 97))
  .join("");
assert(readFileSync("../.env.example", "utf8").includes("EXTENSION_ID=" + id));
for (const file of [
  manifest.action.default_popup,
  manifest.background.service_worker,
  manifest.options_page.split("#")[0],
  ...Object.values(manifest.icons),
])
  assert(readFileSync("dist/" + file).length);
const { window } = new JSDOM('<div id="root"></div>', {
  url: "https://127.0.0.1:8443/workspace.html",
  pretendToBeVisual: true,
});
globalThis.window = window;
for (const key of [
  "location",
  "document",
  "File",
  "HTMLElement",
  "Element",
  "Node",
  "FormData",
  "MutationObserver",
  "XMLHttpRequest",
  "getComputedStyle",
])
  globalThis[key] = window[key];
window.scrollTo = () => {};
window.HTMLDialogElement.prototype.showModal = function () {
  this.open = true;
};
window.HTMLDialogElement.prototype.close = function () {
  this.open = false;
};
globalThis.matchMedia = () => ({
  matches: false,
  addEventListener() {},
  removeEventListener() {},
});
const listeners = new Set();
const changed = () => {
  for (const fn of listeners) fn();
};
function area() {
  const data = {};
  return {
    get: async () => ({ ...data }),
    set: async (values) => {
      Object.assign(data, values);
      changed();
    },
    remove: async (k) => {
      delete data[k];
      changed();
    },
  };
}
let worker, created;
globalThis.chrome = {
  action: {
    setBadgeText: async () => {},
    setBadgeBackgroundColor: async () => {},
  },
  alarms: { create: async () => {}, onAlarm: { addListener() {} } },
  offscreen: {},
  storage: {
    session: area(),
    local: area(),
    onChanged: {
      addListener: (fn) => listeners.add(fn),
      removeListener: (fn) => listeners.delete(fn),
    },
  },
  runtime: {
    id,
    getContexts: async () => [],
    ContextType: { OFFSCREEN_DOCUMENT: "OFFSCREEN_DOCUMENT" },
    getURL: (path) => "chrome-extension://" + id + "/" + path,
    onMessage: { addListener: (fn) => (worker = fn) },
    sendMessage: (message) =>
      new Promise((resolve) => worker(message, { id }, resolve)),
  },
  tabs: {
    onRemoved: { addListener() {} },
    onUpdated: { addListener() {} },
    query: async () => [{ url: "https://example.org", title: "A lecture" }],
    create: async ({ url }) => {
      created = url;
    },
  },
};
await import("../dist/worker.js");
const { screen, fireEvent, configure, waitFor } =
  await import("@testing-library/dom");
configure({ asyncUtilTimeout: 5000 });
const { default: userEvent } = await import("@testing-library/user-event");
const user = userEvent.setup({ document });
function mount(page) {
  const bundle = readFileSync("dist/" + page + ".html", "utf8").match(
    /src="\.\/assets\/(.*?)"/,
  )[1];
  return import("../dist/assets/" + bundle);
}
const click = async (text) => user.click(await screen.findByText(text));
const button = (name) => screen.getByRole("button", { name });
const nav = async (page) =>
  user.click(document.querySelector('nav a[href="#' + page + '"]'));
async function run() {
  await mount("workspace");
  await screen.findByText("Local service online");
  await user.type(screen.getByLabelText("Username"), credentials.username);
  await user.type(screen.getByLabelText("Password"), credentials.password);
  await user.click(button("Sign in"));
  await screen.findByText("Your first session starts here");
  await nav("settings");
  await screen.findByText("Extension preferences");
  await user.selectOptions(screen.getByLabelText("Appearance"), "dark");
  await waitFor(() =>
    assert(document.documentElement.classList.contains("dark")),
  );
  await nav("account");
  await screen.findByLabelText("Current password");
  await nav("privacy");
  await screen.findByText("Automatic deletion");
  await click("Save retention");
  await screen.findByText(/Default retention saved/);
  await nav("actions");
  await screen.findByText("No action items yet");
  await nav("import");
  await screen.findByText("Session title");
  const input = document.querySelector("input[type=file]");
  await user.upload(
    input,
    new File([readFileSync(process.argv[2])], "മലയാളം.wav", {
      type: "audio/wav",
    }),
  );
  fireEvent.change(screen.getByLabelText("Recording date and time"), {
    target: { value: "2026-12-29T11:00" },
  });
  assert(button("Save recording").disabled);
  await user.click(screen.getByRole("checkbox"));
  assert(!button("Save recording").disabled);
  await click("Save recording");
  await screen.findByText("Session details");
  await nav("dashboard");
  await screen.findByText("മലയാളം");
  await nav("history");
  await screen.findByLabelText("Search titles");
  await click("മലയാളം");
  await click("Delete session");
  await click("Delete permanently");
  await screen.findByText("Your first session starts here");
  await user.click(button("Sign out"));
  await screen.findByLabelText("Username");
  assert(!(await chrome.storage.session.get()).login);
  document.getElementById("root").id = "previous";
  document.body.insertAdjacentHTML("beforeend", '<div id="root"></div>');
  await mount("popup");
  await screen.findByText("A lecture");
  await screen.findByText(/Tab sound only/);
  window.close = () => {};
  await click("Open workspace");
  assert(created.endsWith("workspace.html#dashboard"));
  await click("Import recording");
  assert(created.endsWith("workspace.html#import"));
}
try {
  await run();
  process.exit(0);
} catch (error) {
  console.error(
    document.body.textContent.slice(0, 1200),
    error.stack?.slice(0, 800),
  );
  process.exit(1);
}

import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowUpRight,
  Globe2,
  Settings,
  UploadCloud,
  CircleDot,
  Square,
  Trash2,
} from "lucide-react";
import {
  Brand,
  ChooseLanguage,
  ChooseMode,
  Connection,
  Notice,
} from "./components/Common";
import { Button } from "./components/ui/button";
import { useApp } from "./hooks/state";
import type { Draft } from "./capture/store";
import { clock, describe } from "./lib/utils";
import "./style.css";

type Status = Draft & { level?: number };
async function command(
  op: string,
  params: object = {},
): Promise<Status | null> {
  const reply = await chrome.runtime.sendMessage({
    target: "worker",
    op,
    ...params,
  });
  if (!reply || reply.error)
    throw Error(
      reply?.error || "Reopen the popup to reconnect to the recorder.",
    );
  return reply.data;
}
function Popup() {
  const { prefs, save, user, online, login } = useApp();
  const [tab, setTab] = useState<chrome.tabs.Tab>(),
    [status, setCurrent] = useState<Status | null>();
  // An account switch immediately hides a previous owner’s private metadata.
  const current =
    status === undefined
      ? undefined
      : status && login?.account.id === status.owner
        ? status
        : null;
  const [error, setError] = useState(""),
    [consent, setConsent] = useState(false),
    [busy, setBusy] = useState(false);
  const live = current?.state === "recording";
  useEffect(() => setConsent(false), [login?.token, tab?.id]);
  const permitted = !!tab?.url && /^https?:/.test(tab.url);
  useEffect(() => {
    chrome.tabs
      .query({ active: true, currentWindow: true })
      .then(([tab]) => setTab(tab));
  }, []);
  useEffect(() => {
    let active = true,
      timer: number;
    async function poll() {
      try {
        const data = await command("status");
        if (active) setCurrent(data);
      } catch (e) {
        if (active) setError(describe(e));
      }
      if (active) timer = window.setTimeout(poll, live ? 180 : 1200);
    }
    if (!busy) void poll();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [busy, live, login?.token]);
  async function open(page: string) {
    try {
      if (await chrome.runtime.sendMessage({ page })) {
        window.close();
        return;
      }
    } catch {}
    setError(
      "Could not open the workspace. Reopen the extension and try again.",
    );
  }
  async function control(op: string) {
    if (op === "discard" && !confirm("Discard this recording permanently?"))
      return;
    setError("");
    setBusy(true);
    setConsent(false);
    try {
      const data = await command(op, {
        owner: user?.id,
        consent,
        id: current?.id,
        tabId: tab?.id,
        url: tab?.url,
        language: prefs.language,
        mode: prefs.mode,
      });
      setCurrent(data);
      if (op === "stop" && data) await open("preview");
    } catch (e) {
      setError(describe(e));
    } finally {
      setBusy(false);
    }
  }
  const title = current?.title || tab?.title || "Current tab";
  return (
    <main className="grid gap-3 p-4">
      <div className="flex justify-between items-center">
        <Brand />
        <Button
          aria-label="Settings"
          variant="ghost"
          size="icon"
          onClick={() => open("settings")}
        >
          <Settings />
        </Button>
      </div>
      <div className="flex items-center gap-3 p-3 bg-soft rounded-xl min-w-0">
        <Globe2 className="accent shrink-0" />
        <div className="min-w-0">
          <strong title={title} className="block truncate">
            {title}
          </strong>
          <p className="truncate text-xs">
            {current?.host ||
              (permitted
                ? new URL(tab!.url!).hostname
                : "Choose a normal web tab")}
          </p>
        </div>
      </div>
      {current ? (
        <>
          <div className="recStatus">
            <div className="flex justify-between items-center">
              <b>
                {live
                  ? "Recording tab"
                  : current.state === "ready"
                    ? "Ready to review"
                    : "Incomplete recording"}
              </b>
              <strong>{clock(current.elapsed)}</strong>
            </div>
            {live && (
              <meter
                aria-label="Tab audio level"
                min={0}
                max={1}
                value={current.level || 0}
              />
            )}
            <small className="capitalize">
              {current.mode} · {current.language}
            </small>
          </div>
          {live ? (
            <div className="pair">
              <Button
                variant="destructive"
                disabled={busy}
                onClick={() => control("stop")}
              >
                <Square />
                Stop
              </Button>
              <Button
                disabled={busy}
                variant="outline"
                onClick={() => control("discard")}
              >
                <Trash2 />
                Discard
              </Button>
            </div>
          ) : (
            <Button onClick={() => open("preview")}>
              Review recording
              <ArrowUpRight />
            </Button>
          )}
        </>
      ) : (
        <>
          <ChooseMode value={prefs.mode} onChange={(mode) => save({ mode })} />
          <ChooseLanguage
            value={prefs.language}
            onChange={(language) => save({ language })}
          />
          <p className="text-xs">
            Tab sound only. Your own voice may be missing. Import a file to
            include it. Audio stays local.{" "}
            {user && "Keep for " + user.retention_days + " days after upload."}
          </p>
          {user ? (
            <>
              <label className="check">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                />
                I have permission to record and process this tab.
              </label>
              <Button
                disabled={
                  busy ||
                  !consent ||
                  !online ||
                  !permitted ||
                  current === undefined
                }
                onClick={() => control("start")}
              >
                <CircleDot />
                {busy ? "Starting…" : "Start recording"}
              </Button>
            </>
          ) : (
            <p className="text-xs">
              Sign in via the workspace to record this tab.
            </p>
          )}
        </>
      )}
      <Notice message={error} />
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          variant="outline"
          disabled={online === false}
          onClick={() => open("import")}
        >
          <UploadCloud />
          Import recording
        </Button>
        <Button size="sm" variant="ghost" onClick={() => open("dashboard")}>
          Open workspace
          <ArrowUpRight />
        </Button>
      </div>
      <div className="flex items-center justify-between gap-3 border-t border-line pt-3 text-xs">
        <Connection online={online} />
        <span className="truncate">{user?.username}</span>
      </div>
      {online === false && (
        <p>
          Start the local API and verify its certificate. You can still stop a
          running recording.
        </p>
      )}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<Popup />);

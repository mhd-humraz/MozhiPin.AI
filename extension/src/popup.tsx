import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowUpRight,
  Globe2,
  Settings,
  UploadCloud,
  CircleDot,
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
import "./style.css";
function Popup() {
  const { prefs, save, user, online } = useApp();
  const [source, setSource] = useState({
    title: "Current tab",
    host: "Tab information unavailable",
  });
  const [error, setError] = useState("");
  useEffect(() => {
    chrome.tabs.query({ active: true, currentWindow: true }).then(([tab]) => {
      if (tab?.url)
        setSource({
          title: tab.title || "Current tab",
          host: new URL(tab.url).hostname || "Local tab",
        });
    });
  }, []);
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
  return (
    <main className="grid gap-5 p-5">
      <div className="flex justify-between">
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
          <strong className="block truncate">{source.title}</strong>
          <p className="truncate text-xs">{source.host}</p>
        </div>
      </div>
      <ChooseMode value={prefs.mode} onChange={(mode) => save({ mode })} />
      <ChooseLanguage
        value={prefs.language}
        onChange={(language) => save({ language })}
      />
      <div className="grid gap-2">
        <Button disabled={online === false} onClick={() => open("import")}>
          <UploadCloud />
          Import recording
        </Button>
        <Button variant="outline" onClick={() => open("dashboard")}>
          Open workspace
          <ArrowUpRight />
        </Button>
      </div>
      <div className="flex gap-2 items-center justify-center text-muted text-xs">
        <CircleDot size={16} />
        Tab recording unavailable until Phase 2
      </div>
      <div className="flex items-center justify-between gap-3 border-t border-line pt-4 text-xs">
        <Connection online={online} />
        <span className="truncate">
          {user?.username || "Sign in via workspace"}
        </span>
      </div>
      {online === false && (
        <p>Start the local API and verify its certificate.</p>
      )}
      <Notice message={error} />
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<Popup />);

import { useState, useEffect, useRef } from "react";
import { Trash2, AudioLines } from "lucide-react";
import { Button } from "../components/ui/button";
import { Heading, Notice, ArrowLink, Skeleton } from "../components/Common";
import { change, date, clock, size, describe, languages } from "../lib/utils";
import { draft, clearDraft, readAudio, type Draft } from "../capture/store";
import { transfer } from "../capture/transfer";
import { api, ApiError } from "../api/client";

export function Preview({ owner, token }: { owner: string; token: string }) {
  const [record, setRecord] = useState<Draft>(),
    [audio, setAudio] = useState<Blob>(),
    [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false),
    [progress, setProgress] = useState(0),
    [error, setError] = useState("");
  const controller = useRef(new AbortController());
  useEffect(() => {
    let active = true,
      src = "";
    async function load() {
      const { data } = await chrome.runtime.sendMessage({
        target: "worker",
        op: "status",
      });
      const item = await draft(owner);
      if (!item || item.id !== data?.id || item.state === "recording")
        throw Error(
          "No finished recording to review. Open the extension popup to check the recorder.",
        );
      const blob = await readAudio(item);
      if (!active) return;
      setRecord(item);
      setAudio(blob);
      src = URL.createObjectURL(blob);
      setUrl(src);
    }
    load().catch((e) => setError(describe(e)));
    return () => {
      active = false;
      controller.current.abort();
      if (src) URL.revokeObjectURL(src);
    };
  }, [owner]);
  async function submit(discard = false) {
    if (!record || !audio || busy) return;
    if (
      discard &&
      !confirm("Delete this recording, including any uploaded copy?")
    )
      return;
    setBusy(true);
    setError("");
    try {
      await navigator.locks.request("mozhipin-" + record.id, async () => {
        if (discard) {
          const saved = await draft(owner);
          if (saved?.id !== record.id)
            throw Error("Already handled in another workspace.");
          if (saved.session)
            await api("/sessions/" + saved.session, token, "DELETE").catch(
              async (e) => {
                if (!(e instanceof ApiError && e.status === 404)) throw e;
              },
            );
          await clearDraft(record);
          change("dashboard");
        } else {
          const id = await transfer(
            record,
            audio,
            token,
            setProgress,
            controller.current.signal,
          );
          change("session/" + id);
        }
      });
    } catch (e) {
      setError(
        describe(e) +
          " Your local copy is kept for up to 24 hours. Retry after reconnecting.",
      );
      setRecord(await draft(owner));
    } finally {
      setBusy(false);
    }
  }
  if (!record)
    return error ? (
      <>
        <Notice message={error} />
        <ArrowLink href="history">Session history</ArrowLink>
      </>
    ) : (
      <Skeleton />
    );
  return (
    <>
      <Heading
        title="Review recording"
        sub="Listen before sending the recording to your local service."
      />
      <section className="panel padded stack">
        {record.state === "incomplete" && (
          <Notice
            message={
              "Incomplete recording. " +
              (record.reason || "Check the saved audio.")
            }
          />
        )}
        <label>
          Session title
          <input
            maxLength={160}
            disabled={busy || record.submitted}
            value={record.title}
            onChange={(e) => setRecord({ ...record, title: e.target.value })}
          />
        </label>
        <dl className="pair">
          {[
            ["Source", record.host],
            [
              "Recorded",
              date(new Date(record.started).toISOString(), record.zone),
            ],
            [
              "Duration",
              clock(record.elapsed) + " · " + size(audio?.size || 0),
            ],
            [
              "Mode and language",
              record.mode + " · " + languages[record.language],
            ],
          ].map(([label, v]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
        <audio
          controls
          src={url}
          className="w-full"
          onError={() =>
            setError(
              "This browser could not play the recovered recording. Review the source before processing.",
            )
          }
        />
        <p>
          The temporary copy expires within 24 hours. The local service keeps
          this session for {record.days} days from upload.
        </p>
        <Notice message={error} />
        {busy && (
          <div role="status">
            {progress === 100 ? "Validating audio…" : "Saving recording…"}
            <progress max={100} value={progress} className="w-full" />
          </div>
        )}
        <div className="flex flex-wrap gap-3">
          <Button
            disabled={busy || !record.title.trim() || !audio?.size}
            onClick={() => submit()}
          >
            <AudioLines />
            {record.state === "incomplete"
              ? "Process incomplete recording"
              : "Process recording"}
          </Button>
          <Button
            variant="outline"
            disabled={busy}
            className="danger"
            onClick={() => submit(true)}
          >
            <Trash2 />
            Discard recording
          </Button>
        </div>
      </section>
    </>
  );
}

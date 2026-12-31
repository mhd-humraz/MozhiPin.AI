import { useEffect, useRef, useState, type FormEvent } from "react";
import { Trash2, ShieldCheck, FileAudio2 } from "lucide-react";
import { api, type Recording } from "../api/client";
import {
  change,
  describe,
  date,
  size,
  duration,
  languages,
} from "../lib/utils";
import { Heading, Notice, Skeleton, ArrowLink } from "../components/Common";
import { Processing } from "../components/Processing";
import { Button } from "../components/ui/button";

export function Details({ id, token }: { id: string; token: string }) {
  const [item, setItem] = useState<Recording>(),
    [error, setError] = useState(""),
    [status, setStatus] = useState(""),
    [busy, setBusy] = useState(false);
  const modal = useRef<HTMLDialogElement>(null);
  const path = "/sessions/" + id;
  useEffect(() => {
    api<Recording>(path, token).then(setItem, (e) => setError(describe(e)));
  }, [path, token]);
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setStatus("");
    setBusy(true);
    try {
      const retention_days = Number(new FormData(e.currentTarget).get("days"));
      const updated = await api<Recording>(path, token, "PATCH", {
        retention_days,
      });
      setItem((current) => ({ ...current!, ...updated }));
      setStatus("Retention updated.");
    } catch (e) {
      setError(describe(e));
    } finally {
      setBusy(false);
    }
  }
  async function remove() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await api(path, token, "DELETE");
      modal.current?.close();
      change("history");
    } catch (e) {
      modal.current?.close();
      setError(describe(e));
    } finally {
      setBusy(false);
    }
  }
  if (!item)
    return error ? (
      <>
        <Notice message={error} />
        <ArrowLink href="history">Session history</ArrowLink>
      </>
    ) : (
      <Skeleton />
    );
  const m = item.media;
  const pairs = [
    ["Mode", item.mode],
    ["Language", languages[item.language]],
    ["Recorded", date(item.recorded_at, item.time_zone)],
    ["Time zone", item.time_zone],
    ["Source", item.source_host ? "Tab · " + item.source_host : "File import"],
    ["Permission confirmed", date(item.consented_at)],
    ...(m
      ? [
          ["Duration", duration(m.duration_ms)],
          ["File size", size(m.size_bytes)],
          ["Audio", m.format.toUpperCase() + " · " + m.codec.toUpperCase()],
          ["Stream", m.sample_rate + " Hz · " + m.channels + " ch"],
        ]
      : []),
  ];
  return (
    <>
      <ArrowLink href="history">Session history</ArrowLink>
      <Heading
        title={item.title}
        sub={
          item.interrupted
            ? "Incomplete tab recording. Check the saved portion."
            : m
              ? "Audio validated and stored locally."
              : "Incomplete upload. This entry expires within 24 hours."
        }
      >
        <span className={m ? "badge" : "badge waiting"}>
          {m
            ? item.interrupted
              ? "Interrupted"
              : item.source_host
                ? "Recorded"
                : "Imported"
            : "Incomplete"}
        </span>
      </Heading>
      {m && (
        <Processing token={token} path={path} interrupted={item.interrupted} />
      )}
      <section className="panel padded stack">
        <h2>
          <FileAudio2 />
          Session details
        </h2>
        <dl className="pair">
          {pairs.map(([name, value]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="panel padded stack">
        <h2>
          <ShieldCheck />
          Privacy and retention
        </h2>
        {m && (
          <form onSubmit={save} className="stack">
            <p>
              Scheduled for deletion on {date(item.retention_until)} (local
              time).
            </p>
            <div className="flex items-center gap-4 flex-wrap">
              <label className="inline-days">
                Days from import
                <input
                  name="days"
                  type="number"
                  min="1"
                  max="365"
                  required
                  defaultValue={Math.round(
                    (Date.parse(item.retention_until) -
                      Date.parse(item.created_at)) /
                      86400000,
                  )}
                />
              </label>
              <Button variant="outline" disabled={busy}>
                Update retention
              </Button>
            </div>
          </form>
        )}
        <Notice message={status} success />
        <Notice message={error} />
        <Button
          variant="outline"
          className="self-start danger"
          disabled={busy}
          onClick={() => modal.current?.showModal()}
        >
          <Trash2 />
          Delete session
        </Button>
      </section>
      <dialog
        ref={modal}
        aria-labelledby="delete-title"
        aria-describedby="delete-description"
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
      >
        <div className="stack">
          <h2 id="delete-title">Delete this session?</h2>
          <p id="delete-description">
            This permanently removes the recording and session details.
            Downloaded copies remain on your device.
          </p>
          <div className="flex gap-3 flex-wrap">
            <Button
              variant="outline"
              autoFocus
              disabled={busy}
              onClick={() => modal.current?.close()}
            >
              Cancel
            </Button>
            <Button variant="destructive" disabled={busy} onClick={remove}>
              {busy ? "Deleting…" : "Delete permanently"}
            </Button>
          </div>
        </div>
      </dialog>
    </>
  );
}

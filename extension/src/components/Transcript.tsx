import { useEffect, useRef, useState } from "react";
import { Check, Copy, Edit3, Search } from "lucide-react";
import { api } from "../api/client";
import { clock, describe, date } from "../lib/utils";
import { Button } from "./ui/button";
import { Notice, Skeleton } from "./Common";

import { ReviewPanel } from "./ReviewPanel";

type Line = {
  id: string;
  source_id: string;
  start_ms: number;
  end_ms: number;
  speaker: string;
  text: string;
  original: string;
  uncertain: boolean;
  recognition: { language: string; model: string; device: string };
};
type Transcript = {
  revision_id: string;
  number: number;
  segments: Line[];
  history: { id: string; number: number; created_at: string }[];
};

export function TranscriptPanel({
  token,
  path,
  time,
  seek,
}: {
  token: string;
  path: string;
  time: number;
  seek: (ms: number) => void;
}) {
  const [doc, setDoc] = useState<Transcript>(),
    [query, setQuery] = useState(""),
    [editing, setEditing] = useState<Line>(),
    [compare, setCompare] = useState(false);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const request = useRef(0);
  async function load(revision?: string) {
    const sequence = ++request.current;
    try {
      const value = await api<Transcript>(
        path + "/transcript" + (revision ? "?revision=" + revision : ""),
        token,
      );
      if (sequence === request.current) {
        setDoc(value);
        setSelected([]);
        setError("");
        setEditing(undefined);
        return true;
      }
    } catch (e) {
      if (sequence === request.current) setError(describe(e));
    }
    return false;
  }
  useEffect(() => {
    void load();
    return () => {
      request.current++;
    };
  }, [token, path]);
  async function save() {
    if (!doc || !editing) return;
    setBusy(true);
    setNotice("");
    try {
      await api("/segments/" + editing.id, token, "PATCH", {
        expected_revision: doc.revision_id,
        text: editing.text,
        speaker: editing.speaker.trim() || "Unknown",
      });
      if (await load()) {
        setNotice("Saved a new revision.");
      } else {
        // PATCH succeeded, but the current UI still refers to the superseded
        // revision. Never leave its approval controls on screen.
        setDoc(undefined);
        setEditing(undefined);
        setError(
          "Correction saved. Reload the latest revision before reviewing.",
        );
      }
    } catch (e) {
      setError(describe(e));
    } finally {
      setBusy(false);
    }
  }
  async function copy() {
    if (!doc) return;
    try {
      await navigator.clipboard.writeText(
        doc.segments
          .map(
            (s) => "[" + clock(s.start_ms) + "] " + s.speaker + ": " + s.text,
          )
          .join("\n"),
      );
      setNotice("Transcript copied.");
    } catch {
      setError("Clipboard unavailable. Select the text and copy it manually.");
    }
  }
  if (!doc)
    return error ? (
      <>
        <Notice message={error} />
        <Button onClick={() => load()}>Reload</Button>
      </>
    ) : (
      <Skeleton />
    );
  const latest = doc.revision_id === doc.history[0].id;
  const filtered = doc.segments.filter((s) =>
    (s.speaker + " " + s.text)
      .toLocaleLowerCase()
      .includes(query.trim().toLocaleLowerCase()),
  );
  return (
    <div className="reviewSplit">
      <section className="panel transcript">
        <div className="sectiontitle">
          <h2>Transcript</h2>
          <Button
            variant="outline"
            size="sm"
            disabled={!doc.segments.length}
            onClick={copy}
          >
            <Copy />
            Copy transcript
          </Button>
        </div>
        <div className="filters">
          <label className="search">
            <Search />
            <input
              type="search"
              placeholder="Find text or speaker"
              aria-label="Search transcript"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          <select
            aria-label="Revision history"
            disabled={busy}
            value={doc.revision_id}
            onChange={(e) => {
              setNotice("");
              void load(e.target.value);
            }}
          >
            {doc.history.map((r) => (
              <option key={r.id} value={r.id}>
                {r.number ? "Revision " + r.number : "Original"} ·{" "}
                {date(r.created_at)}
              </option>
            ))}
          </select>
          {doc.number > 0 && (
            <label className="check">
              <input
                type="checkbox"
                checked={compare}
                onChange={(e) => setCompare(e.target.checked)}
              />
              Compare original
            </label>
          )}
        </div>
        <div aria-live="polite">
          <Notice message={notice} success />
          <Notice message={error} />
          {error && (
            <Button size="sm" variant="outline" onClick={() => load()}>
              Reload latest
            </Button>
          )}
        </div>
        {!latest && (
          <p className="p-4">
            Viewing a historical revision. Select the latest revision to edit.
          </p>
        )}
        {!filtered.length && (
          <p className="p-6">
            {doc.segments.length
              ? "No matching segments."
              : "No speech detected."}
          </p>
        )}
        <ol>
          {filtered.map((s) => {
            const highlighted = s.start_ms <= time && time < s.end_ms;
            return (
              <li
                key={s.source_id}
                id={"segment-" + s.id}
                className={
                  "turn " +
                  (highlighted ? "speaking" : "") +
                  (selected.includes(s.id) ? " cited" : "")
                }
                aria-current={highlighted ? "true" : undefined}
              >
                <button
                  className="timestamp"
                  aria-label={"Seek to " + clock(s.start_ms)}
                  onClick={() => seek(s.start_ms)}
                >
                  {clock(s.start_ms)}
                </button>
                {editing?.id === s.id ? (
                  <div className="stack">
                    <label>
                      Speaker
                      <input
                        maxLength={100}
                        value={editing.speaker}
                        onChange={(e) =>
                          setEditing({ ...editing, speaker: e.target.value })
                        }
                      />
                    </label>
                    <label>
                      Transcript text
                      <textarea
                        maxLength={5000}
                        rows={4}
                        value={editing.text}
                        onChange={(e) =>
                          setEditing({ ...editing, text: e.target.value })
                        }
                      />
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        disabled={!editing.text.trim() || busy}
                        onClick={save}
                      >
                        <Check />
                        Save revision
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busy}
                        onClick={() => setEditing(undefined)}
                      >
                        Cancel
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div>
                    <div className="flex flex-wrap gap-2 items-center">
                      <b>{s.speaker}</b>
                      {s.uncertain && (
                        <span className="badge waiting">Check wording</span>
                      )}
                      <small>
                        {[s.recognition.model, s.recognition.language]
                          .filter(Boolean)
                          .join(" · ")}
                      </small>
                    </div>
                    <button
                      dir="auto"
                      className="turntext"
                      onClick={() => seek(s.start_ms)}
                    >
                      {s.text}
                    </button>
                    {compare && s.original !== s.text && (
                      <p className="original">Original · {s.original}</p>
                    )}
                  </div>
                )}
                {latest && editing?.id !== s.id && (
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={"Edit at " + clock(s.start_ms)}
                    disabled={!!editing}
                    onClick={() => {
                      setEditing(s);
                      setNotice("");
                    }}
                  >
                    <Edit3 />
                  </Button>
                )}
              </li>
            );
          })}
        </ol>
      </section>
      <ReviewPanel
        key={doc.revision_id}
        token={token}
        path={path}
        revision={doc.revision_id}
        lines={doc.segments}
        select={(lines, target) => {
          setQuery("");
          setSelected(lines.map((s) => s.id));
          seek(target.start_ms);
          window.requestAnimationFrame(() =>
            document
              .getElementById("segment-" + target.id)
              ?.scrollIntoView?.({ block: "nearest" }),
          );
        }}
      />
    </div>
  );
}

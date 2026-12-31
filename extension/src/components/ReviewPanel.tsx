import { useEffect, useRef, useState } from "react";
import {
  BookOpen,
  ListChecks,
  StickyNote,
  FileDown,
  RotateCcw,
  Sparkles,
  Plus,
} from "lucide-react";
import { api } from "../api/client";
import {
  version,
  update,
  download,
  type Review,
  type Source,
} from "../api/review";
import { clock, date, duration, describe } from "../lib/utils";
import { Button } from "./ui/button";
import { Notice, Skeleton } from "./Common";
import { ClaimCard } from "./ClaimCard";

const tabs = [
  ["Summary", BookOpen],
  ["Tasks", ListChecks],
  ["Notes", StickyNote],
  ["Export", FileDown],
] as const;
export function ReviewPanel({
  token,
  path,
  revision,
  lines,
  select,
}: {
  token: string;
  path: string;
  revision: string;
  lines: Source[];
  select: (sources: Source[], target: Source) => void;
}) {
  const [tab, setTab] = useState<string>("Summary"),
    [r, setR] = useState<Review>(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [note, setNote] = useState<string>(),
    [baseVersion, setBaseVersion] = useState<number>(),
    [saved, setSaved] = useState(false),
    [include, setInclude] = useState(false),
    [chosen, setChosen] = useState<string[]>([]),
    [kind, setKind] = useState("overview");
  const request = useRef(0),
    key = useRef(crypto.randomUUID());
  async function load(id?: string) {
    const n = ++request.current;
    try {
      const data = await api<Review>(
        path + "/review?revision=" + revision + (id ? "&draft=" + id : ""),
        token,
      );
      if (n === request.current && data.outputs) {
        setR(data);
        setError("");
        return true;
      }
    } catch (e) {
      if (n === request.current) setError(describe(e));
    }
    return false;
  }
  const job = r?.history[0],
    working = job?.state === "queued" || job?.state === "running";
  useEffect(() => {
    void load();
    return () => {
      request.current++;
    };
  }, [path, token, revision]);
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(() => void load(), 3000);
    return () => clearInterval(timer);
  }, [working]);
  async function run(work: () => Promise<unknown>, refresh = true) {
    setBusy(true);
    setError("");
    try {
      await work();
      if (refresh && !(await load())) {
        // A write may have succeeded even when fetching refreshed state failed.
        // Hide obsolete approvals rather than imply the old edition is current.
        setR(undefined);
        setError(
          "Change submitted. Refresh the review to verify the current state.",
        );
        return false;
      }
      return true;
    } catch (e) {
      setError(describe(e));
      return false;
    } finally {
      setBusy(false);
    }
  }
  async function generate() {
    if (
      await run(() =>
        api(
          path + "/regenerate",
          token,
          "POST",
          { expected_revision: revision },
          key.current,
        ),
      )
    )
      key.current = crypto.randomUUID();
  }
  if (!r)
    return (
      <section className="panel padded">
        {error ? (
          <>
            <Notice message={error} />
            <Button onClick={() => load()}>Retry</Button>
          </>
        ) : (
          <Skeleton />
        )}
      </section>
    );
  const draft = r.draft,
    locked = !r.current || (!!draft && draft.state !== "ready"),
    tasks = tab === "Tasks",
    outputs = r.outputs.filter((x) => !!x.task === tasks),
    approved = r.outputs.filter(
      (o) => o.approval === "approved" && o.validation !== "invalid",
    ),
    count = r.outputs.filter((x) => x.task).length;
  return (
    <section className="panel review">
      <nav aria-label="Review sections">
        {tabs.map(([name, Icon]) => (
          <button
            key={name}
            aria-pressed={tab === name}
            onClick={() => setTab(name)}
          >
            <Icon size={16} />
            {name}
            {name === "Tasks" && count ? " · " + count : ""}
          </button>
        ))}
      </nav>
      <div className="reviewBody">
        <div className="reviewTitle">
          <div>
            <small>
              REVISION {r.number} · {r.mode.toUpperCase()}
            </small>
            <h2>
              {tab === "Summary"
                ? r.mode === "meeting"
                  ? "Meeting minutes"
                  : "Lecture notes"
                : tasks
                  ? "Action items"
                  : tab === "Notes"
                    ? "Personal notes"
                    : "Export preview"}
            </h2>
          </div>
          {r.current && !working && tab === "Summary" && !!lines.length && (
            <Button
              size="sm"
              variant={draft ? "outline" : "default"}
              disabled={busy}
              onClick={generate}
            >
              {draft ? <RotateCcw /> : <Sparkles />}
              {draft ? "Regenerate" : "Generate"}
            </Button>
          )}
        </div>
        {(tab === "Summary" || tasks) && (
          <>
            {working && (
              <p role="status" className="statusBox">
                {job.state === "queued"
                  ? "Queued · Start Redis and the worker if this persists."
                  : "Reading transcript locally · Batch " +
                    (job.parameters.batch || 1)}{" "}
                You can close this page.
              </p>
            )}
            {job?.error && (
              <Notice
                message={
                  job.error +
                  " Your transcript is safe. You can add items manually."
                }
              />
            )}
            {draft && (
              <label>
                Draft history
                <select
                  disabled={busy || working}
                  value={draft.id}
                  onChange={(e) => load(e.target.value)}
                >
                  {r.history
                    .filter((d) => ["stale", "ready"].includes(d.state))
                    .map((d) => (
                      <option key={d.id} value={d.id}>
                        Edition {d.edition} · {d.model} · {d.state}
                      </option>
                    ))}
                </select>
              </label>
            )}
          </>
        )}
        {locked && (
          <p className="statusBox">
            Historical review · Approvals and deadlines from this version cannot
            be exported.
          </p>
        )}
        {error && (
          <>
            <Notice message={error} />
            <Button variant="outline" size="sm" onClick={() => load()}>
              Refresh review
            </Button>
          </>
        )}
        {tab === "Notes" ? (
          <>
            <p>
              Only you can read these notes. They stay out of AI prompts and
              exports.
            </p>
            <label>
              My notes
              <textarea
                rows={10}
                value={note ?? r.note.body}
                maxLength={20000}
                onChange={(e) => {
                  setBaseVersion(baseVersion ?? r.note.version);
                  setNote(e.target.value);
                  setSaved(false);
                }}
              />
            </label>
            <Button
              disabled={busy || note === undefined}
              onClick={async () => {
                if (
                  await run(() =>
                    api(path + "/notes", token, "PUT", {
                      version: baseVersion ?? r.note.version,
                      body: note,
                    }),
                  )
                ) {
                  setSaved(true);
                  setBaseVersion(undefined);
                  setNote(undefined);
                }
              }}
            >
              Save notes
            </Button>
            {saved && (
              <small role="status">
                Notes saved · Version {r.note.version}
              </small>
            )}
          </>
        ) : tab === "Export" ? (
          <>
            <p>
              Approved claims · {approved.filter((o) => !o.task).length} /{" "}
              Approved tasks · {approved.filter((o) => o.task).length} /{" "}
              {r.outputs.length - approved.length} omitted
            </p>
            {!locked && !!approved.length ? (
              <div className="paper">
                <small>
                  MozhiPin AI ·{" "}
                  {r.mode === "meeting" ? "Meeting minutes" : "Lecture notes"}
                </small>
                <h3>{r.title}</h3>
                <small>
                  {date(r.recorded_at, r.time_zone)} · {r.time_zone} ·{" "}
                  {duration(r.duration_ms)}
                </small>
                {approved.map((o) => (
                  <div key={o.id}>
                    <b>{o.label}</b>
                    {o.question && <p>{o.question}</p>}
                    <p>{o.task?.title || o.content}</p>
                    {o.task && (
                      <>
                        <p>{o.task.description}</p>
                        <p>
                          {[
                            o.task.assignee,
                            o.task.priority,
                            o.task.progress.replace("_", " "),
                            o.task.confirmed_date &&
                              "Due " + o.task.confirmed_date,
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </p>
                      </>
                    )}
                    <small>
                      Source ·{" "}
                      {o.sources.map((s) => clock(s.start_ms)).join(" · ")}
                    </small>
                  </div>
                ))}
                {include && (
                  <details>
                    <summary>Transcript · {lines.length} segments</summary>
                    {lines.map((l) => (
                      <p key={l.id}>
                        {clock(l.start_ms)} · {l.text}
                      </p>
                    ))}
                  </details>
                )}
              </div>
            ) : (
              <p>Approve items in the current draft to prepare a download.</p>
            )}
            <label className="check">
              <input
                type="checkbox"
                checked={include}
                onChange={(e) => setInclude(e.target.checked)}
              />
              Include the full transcript, including unreviewed speech
            </label>
            <div className="flex flex-wrap gap-2">
              {["pdf", "docx"].map((f) => (
                <Button
                  key={f}
                  disabled={busy || locked || !approved.length}
                  onClick={() =>
                    run(() => download(path, token, r, f, include), false)
                  }
                >
                  <FileDown />
                  {f.toUpperCase()}
                </Button>
              ))}
            </div>
          </>
        ) : (
          <>
            {!outputs.length && !working ? (
              <p>
                {!lines.length
                  ? "No speech to review."
                  : tasks
                    ? "No tasks in this draft. Generate a summary or add an evidence-linked task."
                    : "Generate a draft locally or select transcript passages below to create your own."}
              </p>
            ) : (
              !!outputs.length && (
                <p>
                  Play each source and check its meaning before approving. Only
                  approved items can be exported.
                </p>
              )
            )}
            {!locked && !working && !!lines.length && (
              <details className="manual">
                <summary>
                  <Plus size={16} />
                  Add from transcript
                </summary>
                {!tasks && (
                  <label>
                    Section
                    <select
                      value={kind}
                      onChange={(e) => setKind(e.target.value)}
                    >
                      <option value="overview">Overview</option>
                      <option
                        value={r.mode === "academic" ? "topic" : "discussion"}
                      >
                        {r.mode === "academic" ? "Topic" : "Discussion"}
                      </option>
                    </select>
                  </label>
                )}
                <label>
                  Evidence · select up to five lines
                  <select
                    multiple
                    size={5}
                    value={chosen}
                    onChange={(e) =>
                      setChosen(
                        Array.from(e.target.selectedOptions, (s) => s.value),
                      )
                    }
                  >
                    {lines.map((s) => (
                      <option key={s.id} value={s.id}>
                        {clock(s.start_ms)} · {s.text}
                      </option>
                    ))}
                  </select>
                </label>
                <Button
                  size="sm"
                  disabled={busy || !chosen.length || chosen.length > 5}
                  onClick={async () => {
                    if (
                      await run(() =>
                        api(path + "/manual", token, "POST", {
                          ...version(revision, draft),
                          kind: tasks ? "task" : kind,
                          segment_ids: chosen,
                        }),
                      )
                    )
                      setChosen([]);
                  }}
                >
                  Add for review
                </Button>
              </details>
            )}
            {outputs.map((o, i) => (
              <div key={o.id}>
                {(!i || outputs[i - 1].kind !== o.kind) && <h3>{o.label}</h3>}
                <ClaimCard
                  o={o}
                  number={r.number}
                  locked={locked || busy || working}
                  select={select}
                  change={(action, fields) =>
                    run(() => update(path, token, draft!, o, action, fields))
                  }
                />
              </div>
            ))}
          </>
        )}
      </div>
    </section>
  );
}

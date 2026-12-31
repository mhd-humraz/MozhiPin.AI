import { useState } from "react";
import { Check, Pencil, Play, X, CalendarCheck2 } from "lucide-react";
import { Button } from "./ui/button";
import { clock, date } from "../lib/utils";
import type { Output, Source, Change, Task } from "../api/review";

export function ClaimCard({
  o,
  change,
  select,
  locked,
  number,
}: {
  o: Output;
  change: Change;
  select?: (sources: Source[], target: Source) => void;
  locked: boolean;
  number?: number;
}) {
  const [source, setSource] = useState<Source>(),
    [editing, setEditing] = useState(false);
  const t = o.task,
    valid = o.validation !== "invalid",
    approved = o.approval === "approved",
    rejected = o.approval === "rejected";
  function show(s: Source) {
    setSource(s);
    select?.(o.sources, s);
  }
  const main = t?.title || o.content;
  return (
    <article className="claim" data-output-id={o.id}>
      <div className="claimStatus">
        <span className={"badge " + (approved ? "" : "waiting")}>
          {o.approval === "pending" ? "Pending review" : o.approval}
        </span>
        {o.manual && <small>Added manually</small>}
        {o.validation === "uncertain" && (
          <strong className="warn">Check audio</strong>
        )}
        {!!t && <small>{t.progress.replace("_", " ")}</small>}
        {t?.overdue && <b className="danger">Overdue</b>}
      </div>
      {o.question && <strong>{o.question}</strong>}
      {o.sources.length ? (
        <button
          className={"claimBody " + (t ? "font-bold" : "")}
          onClick={() => show(o.sources[0])}
          dir="auto"
        >
          {main}
        </button>
      ) : (
        <p>{main}</p>
      )}
      <div className="flex gap-2 flex-wrap">
        {o.sources.map((s) => (
          <button
            className="sourceChip"
            key={s.id}
            data-source-id={s.id}
            aria-label={
              "Play source at " +
              clock(s.start_ms) +
              (s.start_ms % 1000
                ? "." + String(s.start_ms % 1000).padStart(3, "0")
                : "")
            }
            onClick={() => show(s)}
          >
            <Play size={12} />
            {clock(s.start_ms)}
            {s.start_ms % 1000
              ? "." + String(s.start_ms % 1000).padStart(3, "0")
              : ""}
          </button>
        ))}
      </div>
      {source && (
        <blockquote>
          <small>
            Source {number !== undefined ? "· Revision " + number : ""} ·{" "}
            {clock(source.start_ms)}
          </small>
          <span dir="auto">{source.text}</span>
        </blockquote>
      )}
      {!valid && (
        <p className="danger">
          Missing or changed evidence. Regenerate before approval.
        </p>
      )}
      {t && (
        <TaskDetails
          key={t.id + o.approval + t.confirmed_date + t.history.length}
          t={t}
          locked={locked || !valid}
          change={change}
          editing={editing}
          close={() => setEditing(false)}
          rejected={rejected}
        />
      )}
      {!locked && valid && !editing && (
        <footer>
          {!approved && (
            <Button size="sm" onClick={() => change("approve")}>
              <Check />
              Approve
            </Button>
          )}
          {!rejected && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => change("reject")}
            >
              <X />
              Reject
            </Button>
          )}
          {t && (
            <Button size="sm" variant="ghost" onClick={() => setEditing(true)}>
              <Pencil />
              Edit task
            </Button>
          )}
          {t && approved && (
            <>
              {t.progress === "open" && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => change("start")}
                >
                  Start work
                </Button>
              )}
              {t.progress === "completed" ? (
                <Button size="sm" onClick={() => change("reopen")}>
                  Reopen
                </Button>
              ) : (
                <Button size="sm" onClick={() => change("complete")}>
                  Complete
                </Button>
              )}
            </>
          )}
        </footer>
      )}
    </article>
  );
}

function TaskDetails({
  t,
  locked,
  editing,
  close,
  rejected,
  change,
}: {
  t: Task;
  locked: boolean;
  editing: boolean;
  close: () => void;
  rejected: boolean;
  change: Change;
}) {
  const [due, setDue] = useState(t.confirmed_date || t.proposed_date || "");
  if (editing)
    return (
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          if (await change("edit", { fields: Object.fromEntries(form) }))
            close();
        }}
      >
        <label>
          Task title
          <input name="title" required maxLength={220} defaultValue={t.title} />
        </label>
        <label>
          Description
          <textarea
            name="description"
            maxLength={26000}
            rows={3}
            defaultValue={t.description || ""}
          />
        </label>
        <label>
          Assignee
          <input
            name="assignee"
            maxLength={120}
            defaultValue={t.assignee || ""}
          />
        </label>
        <label>
          Priority
          <input
            name="priority"
            maxLength={60}
            defaultValue={t.priority || ""}
          />
        </label>
        <p>
          Saving returns this task to review and clears its confirmed deadline.
        </p>
        <footer>
          <Button disabled={locked} size="sm">
            Save changes
          </Button>
          <Button type="button" size="sm" variant="outline" onClick={close}>
            Cancel
          </Button>
        </footer>
      </form>
    );
  return (
    <>
      {t.description && t.description !== t.title && (
        <p dir="auto">{t.description}</p>
      )}
      <dl className="slots">
        <div>
          <dt>Assignee</dt>
          <dd>{t.assignee || "Unassigned"}</dd>
        </div>
        <div>
          <dt>Priority</dt>
          <dd>{t.priority || "Not stated"}</dd>
        </div>
        <div>
          <dt>Spoken deadline</dt>
          <dd>{t.raw_deadline || "None"}</dd>
        </div>
        <div>
          <dt>Proposed</dt>
          <dd>{t.proposed_date || "Unresolved"}</dd>
        </div>
      </dl>
      <strong>Confirmed due · {t.confirmed_date || "No date"}</strong>
      {!locked && !rejected && (
        <div className="due">
          <input
            type="date"
            aria-label={"Due date for " + t.title}
            value={due}
            onChange={(e) => setDue(e.target.value)}
          />
          <Button
            size="sm"
            variant="outline"
            disabled={due === (t.confirmed_date || "")}
            onClick={() =>
              change("confirm_date", { confirmed_date: due || null })
            }
          >
            <CalendarCheck2 />
            {due ? "Confirm date" : "Clear date"}
          </Button>
        </div>
      )}
      <details>
        <summary>Task history · {t.history.length}</summary>
        {t.history.map((h, i) => (
          <div key={i} className="mt-2">
            <small>
              {date(h.at)} · {h.action.replace("_", " ")} ·{" "}
              {h.state.replace("_", " ")}
            </small>
            {h.fields &&
              Object.entries(h.fields)
                .filter(([, v]) => v)
                .map(([key, val]) => (
                  <p key={key}>
                    {key.replace("_", " ")} · {val}
                  </p>
                ))}
            {h.confirmed_date && <p>{h.confirmed_date}</p>}
          </div>
        ))}
      </details>
    </>
  );
}

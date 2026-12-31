import { useState, useEffect } from "react";
import { ListChecks, Search } from "lucide-react";
import { api } from "../api/client";
import { update, type Draft, type Output } from "../api/review";
import { ClaimCard } from "../components/ClaimCard";
import { Notice, Heading, ArrowLink, Skeleton } from "../components/Common";
import { describe } from "../lib/utils";
import { Button } from "../components/ui/button";
type Row = { session_id: string; title: string; draft: Draft; output: Output };
export function Actions({ token }: { token: string }) {
  const [rows, setRows] = useState<Row[]>(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [status, setStatus] = useState(""),
    [query, setQuery] = useState(""),
    [session, setSession] = useState("");
  async function load() {
    try {
      setRows(await api<Row[]>("/tasks", token));
      setError("");
    } catch (e) {
      setError(describe(e));
    }
  }
  useEffect(() => {
    void load();
  }, [token]);
  const matches = rows?.filter(({ output: o, title, session_id }) => {
    const t = o.task!;
    return (
      (!session || session === session_id) &&
      (!status ||
        o.approval === status ||
        (o.approval === "approved" && t.progress === status) ||
        (status === "overdue" && t.overdue)) &&
      [title, t.title, t.description, t.assignee, t.priority]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase())
    );
  });
  const sessions = new Map(rows?.map((r) => [r.session_id, r.title]));
  return (
    <>
      <Heading
        title="Action items"
        sub="Review commitments and track approved work across sessions."
      />
      {error && (
        <>
          <Notice message={error} />
          <Button onClick={load}>Refresh tasks</Button>
        </>
      )}
      {!rows && !error ? (
        <Skeleton />
      ) : rows && !rows.length ? (
        <section className="panel empty">
          <span className="tile">
            <ListChecks />
          </span>
          <h2>No action items yet</h2>
          <p>
            Generate a draft in a transcribed session or add a task from its
            source.
          </p>
          <ArrowLink href="history">View session history</ArrowLink>
        </section>
      ) : (
        rows && (
          <>
            <section className="panel padded stack">
              <div className="flex gap-4 flex-wrap">
                <b>
                  {rows.filter((r) => r.output.approval === "pending").length}{" "}
                  to review
                </b>
                <b>
                  {
                    rows.filter((r) => r.output.task?.progress === "completed")
                      .length
                  }{" "}
                  completed
                </b>
                <b className="danger">
                  {rows.filter((r) => r.output.task?.overdue).length} overdue
                </b>
              </div>
              <div className="taskFilters">
                <label className="search">
                  <Search />
                  <input
                    type="search"
                    aria-label="Search tasks"
                    placeholder="Find a task or assignee"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                  />
                </label>
                <select
                  aria-label="Filter status"
                  value={status}
                  onChange={(e) => setStatus(e.target.value)}
                >
                  <option value="">All statuses</option>
                  {[
                    "pending",
                    "approved",
                    "rejected",
                    "open",
                    "in_progress",
                    "completed",
                    "overdue",
                  ].map((v) => (
                    <option key={v} value={v}>
                      {v === "pending"
                        ? "Pending review"
                        : v[0].toUpperCase() + v.slice(1).replace("_", " ")}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Filter session"
                  value={session}
                  onChange={(e) => setSession(e.target.value)}
                >
                  <option value="">All sessions</option>
                  {[...sessions].map(([id, label]) => (
                    <option key={id} value={id}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
            </section>
            {!matches?.length && <p>No matching tasks. Try another filter.</p>}
            <div className="taskGrid">
              {matches?.map((r) => (
                <section className="panel padded" key={r.output.id}>
                  <ArrowLink href={"session/" + r.session_id}>
                    {r.title}
                  </ArrowLink>
                  <ClaimCard
                    o={r.output}
                    locked={busy}
                    change={async (action, fields) => {
                      setBusy(true);
                      try {
                        await update(
                          "/sessions/" + r.session_id,
                          token,
                          r.draft,
                          r.output,
                          action,
                          fields,
                        );
                        await load();
                        return true;
                      } catch (e) {
                        setError(describe(e));
                        return false;
                      } finally {
                        setBusy(false);
                      }
                    }}
                  />
                </section>
              ))}
            </div>
          </>
        )
      )}
    </>
  );
}

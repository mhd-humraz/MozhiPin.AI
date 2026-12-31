import { useEffect, useState } from "react";
import {
  Clock3,
  GraduationCap,
  UsersRound,
  AudioLines,
  ChevronRight,
  Search,
  FileAudio2,
} from "lucide-react";
import { api, type Recording } from "../api/client";
import { duration, describe, date } from "../lib/utils";
import {
  Heading,
  ImportLink,
  Notice,
  Skeleton,
  ArrowLink,
  Wave,
} from "../components/Common";
import { Button } from "../components/ui/button";

function Rows({ items }: { items: Recording[] }) {
  return (
    <ul>
      {items.map((row) => (
        <li key={row.id}>
          <a className="session" href={"#session/" + row.id}>
            <span className={"tile " + row.mode}>
              {row.mode === "academic" ? <GraduationCap /> : <UsersRound />}
            </span>
            <span className="min-w-0 flex-1">
              <strong className="block truncate">{row.title}</strong>
              <small className="capitalize">
                {row.mode} · {date(row.recorded_at, row.time_zone)}
              </small>
            </span>
            <span className="text-muted tabular-nums">
              {row.media && duration(row.media.duration_ms)}
            </span>
            <span
              className={
                row.media && !["failed", "incomplete"].includes(row.state)
                  ? "badge capitalize"
                  : "badge waiting capitalize"
              }
            >
              {!row.media
                ? "Incomplete"
                : row.state === "imported" && row.source_host
                  ? "Recorded"
                  : row.state}
            </span>
            <ChevronRight size={17} className="text-muted" />
          </a>
        </li>
      ))}
    </ul>
  );
}

export function Library({
  token,
  history,
}: {
  token: string;
  history: boolean;
}) {
  const [rows, setRows] = useState<Recording[]>(),
    [error, setError] = useState("");
  const [query, setQuery] = useState(""),
    [mode, setMode] = useState(""),
    [page, setPage] = useState(0),
    [hasNext, setHasNext] = useState(false);
  const [totals, setTotals] = useState<{
    recordings: number;
    duration_ms: number;
    academic: number;
    meetings: number;
  }>();
  const pageSize = 25;
  useEffect(() => {
    let active = true,
      version = 0;
    setRows(undefined);
    setError("");
    function load() {
      const request = ++version;
      const params = new URLSearchParams({
        limit: String(history ? pageSize + 1 : 5),
        offset: String(history ? page * pageSize : 0),
      });
      if (history && query.trim()) params.set("q", query.trim());
      if (history && mode) params.set("mode", mode);
      Promise.all([
        api<Recording[]>("/sessions?" + params, token),
        history
          ? Promise.resolve(undefined)
          : api<typeof totals>("/sessions/stats", token),
      ]).then(
        ([items, stats]) => {
          if (!active || request !== version) return;
          setHasNext(history && items.length > pageSize);
          setRows(history ? items.slice(0, pageSize) : items);
          setTotals(stats);
          setError("");
        },
        (e) => {
          if (active && request === version) setError(describe(e));
        },
      );
    }
    const first = setTimeout(load, history ? 200 : 0);
    window.addEventListener("focus", load);
    const timer = setInterval(load, 60000);
    return () => {
      active = false;
      clearTimeout(first);
      clearInterval(timer);
      window.removeEventListener("focus", load);
    };
  }, [token, history, query, mode, page]);
  const stats = totals
    ? [
        {
          label: "Recordings",
          value: totals.recordings,
          icon: AudioLines,
          kind: "",
        },
        {
          label: "Total duration",
          value: duration(totals.duration_ms),
          icon: Clock3,
          kind: "meeting",
        },
        {
          label: "Academic",
          value: totals.academic,
          icon: GraduationCap,
          kind: "blue",
        },
        {
          label: "Meetings",
          value: totals.meetings,
          icon: UsersRound,
          kind: "orange",
        },
      ]
    : [];
  return (
    <>
      <Heading
        title={history ? "Session history" : "Dashboard"}
        sub={
          history
            ? "Find a recording by title or session mode."
            : "An overview of your private recordings."
        }
      >
        <ImportLink />
      </Heading>
      <Notice message={error} />
      {!rows && !error ? (
        <Skeleton />
      ) : (
        rows && (
          <>
            {!history && (
              <div className="stats">
                {stats.map(({ label, value, icon: Icon, kind }) => (
                  <div key={label} className="panel">
                    <span className={"tile " + kind}>
                      <Icon />
                    </span>
                    <span>
                      <small>{label}</small>
                      <b>{value}</b>
                    </span>
                  </div>
                ))}
              </div>
            )}
            <section className="panel overflow-hidden">
              {history ? (
                <div className="filters">
                  <label className="search">
                    <Search />
                    <input
                      aria-label="Search titles"
                      placeholder="Search titles"
                      type="search"
                      value={query}
                      maxLength={160}
                      onChange={(e) => {
                        setQuery(e.target.value);
                        setPage(0);
                      }}
                    />
                  </label>
                  <select
                    aria-label="Filter mode"
                    value={mode}
                    onChange={(e) => {
                      setMode(e.target.value);
                      setPage(0);
                    }}
                  >
                    <option value="">All modes</option>
                    <option value="academic">Academic</option>
                    <option value="meeting">Meeting</option>
                  </select>
                </div>
              ) : (
                <div className="sectiontitle">
                  <h2>Recent sessions</h2>
                  <ArrowLink href="history">View all</ArrowLink>
                </div>
              )}
              {rows.length ? (
                <Rows items={rows} />
              ) : history && (query.trim() || mode || page > 0) ? (
                <div className="empty">
                  <Search />
                  <h2>No matching sessions</h2>
                  <Button
                    variant="outline"
                    onClick={() => {
                      setMode("");
                      setQuery("");
                      setPage(0);
                    }}
                  >
                    Clear filters
                  </Button>
                </div>
              ) : (
                <div className="empty">
                  <div className="emptyart">
                    <Wave />
                    <FileAudio2 />
                  </div>
                  <h2>Your first session starts here</h2>
                  <p>
                    Import a lecture or meeting to keep the recording and its
                    details together.
                  </p>
                  <ImportLink />
                  <small>MP3, WAV, M4A, WebM or MP4</small>
                </div>
              )}
              {history && (page > 0 || hasNext) && (
                <div
                  className="flex flex-wrap items-center justify-between gap-3 p-3 border-t border-line"
                  aria-label="History pagination"
                >
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={page === 0}
                    onClick={() => setPage((p) => Math.max(0, p - 1))}
                  >
                    Previous
                  </Button>
                  <span role="status">Page {page + 1}</span>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={!hasNext}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              )}
            </section>
          </>
        )
      )}
    </>
  );
}

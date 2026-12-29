import { useEffect, useState } from "react";
import {
  Clock3,
  GraduationCap,
  UsersRound,
  AudioLines,
  ChevronRight,
  Search,
  FileAudio2,
  ListChecks,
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
    [mode, setMode] = useState("");
  useEffect(() => {
    let active = true;
    function load() {
      api<Recording[]>("/sessions", token).then(
        (items) => {
          if (active) {
            setRows(items);
            setError("");
          }
        },
        (e) => {
          if (active) setError(describe(e));
        },
      );
    }
    load();
    window.addEventListener("focus", load);
    const timer = setInterval(load, 60000);
    return () => {
      active = false;
      clearInterval(timer);
      window.removeEventListener("focus", load);
    };
  }, [token]);
  const complete = rows?.filter((r) => r.media) || [];
  const filtered = history
    ? rows?.filter(
        (r) =>
          (!mode || mode === r.mode) &&
          r.title
            .toLocaleLowerCase()
            .includes(query.trim().toLocaleLowerCase()),
      )
    : rows?.slice(0, 5);
  const stats = [
    { label: "Recordings", value: complete.length, icon: AudioLines, kind: "" },
    {
      label: "Total duration",
      value: duration(
        complete.reduce((n, r) => n + (r.media?.duration_ms || 0), 0),
      ),
      icon: Clock3,
      kind: "meeting",
    },
    {
      label: "Academic",
      value: complete.filter((r) => r.mode === "academic").length,
      icon: GraduationCap,
      kind: "blue",
    },
    {
      label: "Meetings",
      value: complete.filter((r) => r.mode === "meeting").length,
      icon: UsersRound,
      kind: "orange",
    },
  ];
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
                      onChange={(e) => setQuery(e.target.value)}
                    />
                  </label>
                  <select
                    aria-label="Filter mode"
                    value={mode}
                    onChange={(e) => setMode(e.target.value)}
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
              {filtered?.length ? (
                <Rows items={filtered} />
              ) : rows.length ? (
                <div className="empty">
                  <Search />
                  <h2>No matching sessions</h2>
                  <Button
                    variant="outline"
                    onClick={() => {
                      setMode("");
                      setQuery("");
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
            </section>
          </>
        )
      )}
    </>
  );
}
export function Actions() {
  return (
    <>
      <Heading
        title="Action items"
        sub="Follow-ups from lectures and meetings."
      />
      <section className="panel empty">
        <span className="tile">
          <ListChecks />
        </span>
        <h2>No action items yet</h2>
        <p>
          Task extraction and review arrive in Phase 3. Your imported recordings
          are available in session history.
        </p>
        <ArrowLink href="history">View session history</ArrowLink>
      </section>
    </>
  );
}

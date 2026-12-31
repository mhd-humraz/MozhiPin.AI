import { useEffect, useRef, useState } from "react";
import { AudioLines, RotateCcw } from "lucide-react";
import { api, API } from "../api/client";
import { active, watch, type Job } from "../api/jobs";
import { clock, describe } from "../lib/utils";
import { Button } from "./ui/button";
import { Notice } from "./Common";
import { TranscriptPanel } from "./Transcript";

export function Processing({
  token,
  path,
  interrupted,
}: {
  token: string;
  path: string;
  interrupted: boolean;
}) {
  const [job, setJob] = useState<Job | null>(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const [time, setTime] = useState(0),
    [src, setSrc] = useState(""),
    [playError, setPlayError] = useState(""),
    [refresh, setRefresh] = useState(0);
  const audio = useRef<HTMLAudioElement>(null),
    key = useRef(crypto.randomUUID());
  const running = !!job && active(job);
  useEffect(() => {
    api<Job | null>(path + "/job", token).then(setJob, (e) =>
      setError(describe(e)),
    );
  }, [token, path]);
  useEffect(() => {
    if (job && running) return watch(job.id, token, setJob, setError);
  }, [job?.id, running, token]);
  useEffect(() => {
    const controller = new AbortController();
    let url = "";
    async function prepare() {
      setPlayError("");
      setSrc("");
      setTime(0);
      const res = await fetch(API + path + "/audio", {
        headers: { Authorization: "Bearer " + token },
        redirect: "error",
        signal: controller.signal,
      });
      if (!res.ok) throw Error();
      const blob = await res.blob();
      if (!controller.signal.aborted) {
        url = URL.createObjectURL(blob);
        setSrc(url);
      }
    }
    prepare().catch(() => {
      if (!controller.signal.aborted)
        setPlayError(
          "Could not prepare playback. Check your connection and the recording.",
        );
    });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [path, token, refresh]);
  function seek(ms: number) {
    if (!audio.current || !src) {
      setPlayError(
        "Wait for playback to load, then select the timestamp again.",
      );
      return;
    }
    try {
      audio.current.currentTime = ms / 1000;
      setTime(ms);
      setPlayError("");
      void audio.current
        .play()
        .catch(() => setPlayError("Press Play to hear this segment."));
    } catch {
      setPlayError("Playback is not ready. Reload audio and try again.");
    }
  }
  async function submit(action: string) {
    setBusy(true);
    setError("");
    try {
      const url = job ? "/jobs/" + job.id + "/" + action : path + "/process";
      setJob(await api<Job>(url, token, "POST", undefined, key.current));
    } catch (e) {
      setError(describe(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <section className="panel player">
        <div className="flex flex-wrap items-center gap-3">
          <AudioLines className="accent" />
          <b className="tabular-nums">{clock(time)}</b>
          <audio
            className="min-w-0 flex-1"
            controls
            aria-label="Session audio playback"
            preload="metadata"
            src={src || undefined}
            ref={audio}
            onTimeUpdate={(e) => setTime(e.currentTarget.currentTime * 1000)}
            onError={() =>
              src &&
              setPlayError(
                "This audio could not be played. Reload audio and try again.",
              )
            }
          />
          <select
            aria-label="Playback speed"
            defaultValue="1"
            onChange={(e) => {
              if (audio.current)
                audio.current.playbackRate = Number(e.target.value);
            }}
          >
            {[0.5, 0.75, 1, 1.25, 1.5, 1.75, 2].map((x) => (
              <option key={x} value={x}>
                {x}×
              </option>
            ))}
          </select>
        </div>
        {!src && !playError && (
          <small role="status">Preparing local playback…</small>
        )}
        <Notice message={playError} />
        {playError && (
          <Button
            size="sm"
            variant="outline"
            onClick={() => setRefresh((r) => r + 1)}
          >
            Reload audio
          </Button>
        )}
      </section>
      {job?.state === "completed" && job.stage?.startsWith("Review audio") && (
        <Notice message={job.stage} />
      )}
      {job?.state === "completed" ? (
        <TranscriptPanel token={token} path={path} time={time} seek={seek} />
      ) : (
        <section className="panel padded stack">
          <h2>{running ? "Transcribing locally" : "Transcription"}</h2>
          {!job && (
            <p>
              Generate a timestamped transcript on this computer. You can close
              the workspace once queued.
            </p>
          )}
          {running && job && (
            <div role="status">
              <strong className="capitalize">
                {job.state} · {job.stage} · {job.progress}%
              </strong>
              <progress
                className="w-full block mt-2"
                value={job.progress}
                max={100}
              />
              <p className="mt-2">
                {job.state === "queued"
                  ? "If this stays queued, start Redis and the Celery worker."
                  : "You can close this tab. Reopen the session to check progress."}
              </p>
            </div>
          )}
          {job?.state === "cancelled" && (
            <p>
              Transcription cancelled. The original recording is still
              available.
            </p>
          )}
          <Notice message={job?.error} />
          <Notice message={error} />
          {job === undefined && error ? (
            <Button onClick={() => location.reload()}>Reconnect</Button>
          ) : (
            <Button
              disabled={busy || job === undefined}
              variant={running ? "outline" : "default"}
              className="self-start"
              onClick={() =>
                submit(running ? "cancel" : job ? "retry" : "process")
              }
            >
              {running ? (
                "Cancel processing"
              ) : job ? (
                <>
                  <RotateCcw />
                  Retry processing
                </>
              ) : interrupted ? (
                "Process incomplete recording"
              ) : (
                "Process recording"
              )}
            </Button>
          )}
        </section>
      )}
    </>
  );
}

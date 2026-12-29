import { api, API } from "./client";
export type Job = {
  id: string;
  state: "queued" | "running" | "failed" | "completed" | "cancelled";
  stage: string;
  progress: number;
  error?: string;
};
export function active(job: Job) {
  return job.state === "queued" || job.state === "running";
}

// Use fetch instead of EventSource to keep the bearer token out of URLs and logs.
export function watch(
  id: string,
  token: string,
  update: (job: Job) => void,
  problem: (message: string) => void,
) {
  const abort = new AbortController(),
    path = "/jobs/" + id;
  let timer: number;
  async function poll() {
    if (abort.signal.aborted) return;
    try {
      const job = await api<Job>(path, token);
      if (abort.signal.aborted) return;
      update(job);
      problem("");
      if (!active(job)) return;
    } catch {
      problem(
        "Progress unavailable. Check the local service. Retrying automatically.",
      );
    }
    timer = window.setTimeout(poll, 3000);
  }
  async function listen() {
    const res = await fetch(API + path + "/events", {
      headers: { Authorization: "Bearer " + token },
      redirect: "error",
      signal: abort.signal,
    });
    if (!res.ok || !res.body) throw Error();
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += value;
      const parts = buffer.split("\n\n");
      buffer = parts.pop() || "";
      for (const part of parts) {
        if (!part.startsWith("data: ")) continue;
        const job: Job = JSON.parse(part.slice(6));
        update(job);
        if (!active(job)) return;
      }
    }
    await poll();
  }
  listen().catch(() => void poll());
  return () => {
    abort.abort();
    clearTimeout(timer);
  };
}

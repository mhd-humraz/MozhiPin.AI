import { api, upload, type Recording } from "../api/client";
import { draft, saveDraft, clearDraft, type Draft } from "./store";

export async function transfer(
  data: Draft,
  audio: Blob,
  token: string,
  progress: (n: number) => void,
  signal: AbortSignal,
) {
  const original = await draft(data.owner);
  if (original?.id !== data.id || data.state === "recording" || !audio.size)
    throw Error("This recording is unavailable.");
  // Freeze metadata before the first request. A lost response can reuse the exact payload.
  const record = original.submitted ? original : { ...data, submitted: true };
  await saveDraft(record);
  const time = new Date(record.started).toISOString();
  const { id } = await api<{ id: string }>(
    "/sessions",
    token,
    "POST",
    {
      title: record.title,
      mode: record.mode,
      language: record.language,
      recorded_at: time,
      time_zone: record.zone,
      consent: true,
      confirmed_at: time,
      notice_version: "2",
      source: "tab",
      source_host: record.host,
      interrupted: record.state === "incomplete",
      retention_days: record.days,
    },
    record.id,
  );
  await saveDraft({ ...record, session: id });
  const receipt = await api<Recording>("/sessions/" + id, token);
  if (!receipt.media?.validated)
    await upload(
      id,
      new File([audio], "recording.webm", { type: audio.type }),
      token,
      progress,
      signal,
    );
  if (signal.aborted) throw Error("Reopen the recording to finish processing.");
  await api(
    "/sessions/" + id + "/process",
    token,
    "POST",
    undefined,
    record.id,
  );
  await clearDraft(record);
  return id;
}

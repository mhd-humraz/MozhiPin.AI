import {
  api,
  ApiError,
  upload,
  type Recording,
  type User,
} from "../api/client";
import { draft, saveDraft, clearDraft, type Draft } from "./store";

async function verifyOwner(owner: string, token: string) {
  const user = await api<User>("/auth/me", token);
  if (user.id !== owner) throw Error("Sign in as the recording's owner.");
}

async function receipt(record: Draft, token: string) {
  if (record.session) return record.session;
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
      confirmed_at: new Date(record.confirmed ?? record.started).toISOString(),
      notice_version: "2",
      source: "tab",
      source_host: record.host,
      interrupted: record.state === "incomplete",
      retention_days: record.days,
    },
    record.id,
  );
  await saveDraft({ ...record, session: id });
  return id;
}

function check(signal: AbortSignal) {
  if (signal.aborted)
    throw Error("Transfer cancelled. Reopen the recording to continue.");
}

export async function transfer(
  data: Draft,
  audio: Blob,
  token: string,
  progress: (n: number) => void,
  signal: AbortSignal,
) {
  check(signal);
  const original = await draft(data.owner);
  if (original?.id !== data.id || original.state === "recording" || !audio.size)
    throw Error("This recording is unavailable.");
  await verifyOwner(original.owner, token);
  check(signal);
  // Only the title is editable in Preview. Freeze the durable capture metadata
  // before any network side effect; retries reuse the identical payload.
  const record = original.submitted
    ? original
    : { ...original, title: data.title, submitted: true };
  await saveDraft(record);
  check(signal);
  const id = await receipt(record, token);
  check(signal);
  const saved = await api<Recording>("/sessions/" + id, token);
  check(signal);
  if (!saved.media?.validated)
    await upload(
      id,
      new File([audio], "recording.webm", { type: audio.type }),
      token,
      progress,
      signal,
    );
  check(signal);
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

// Call under the same Web Lock as transfer. A lost POST response may mean the
// server already has a session, even when its ID was not persisted locally.
export async function discardTransfer(data: Draft, token: string) {
  const record = await draft(data.owner);
  if (record?.id !== data.id || record.state === "recording")
    throw Error("This recording is unavailable.");
  if (record.submitted || record.session) {
    await verifyOwner(record.owner, token);
    let id: string | undefined;
    try {
      id = await receipt(record, token);
    } catch (error) {
      // 410 is the backend's explicit recently-deleted idempotency fence.
      if (!(error instanceof ApiError && error.status === 410)) throw error;
    }
    if (id) {
      try {
        await api("/sessions/" + id, token, "DELETE");
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 404)) throw error;
      }
    }
  }
  // Keep the local recovery record if the server could not confirm deletion.
  await clearDraft(record);
}

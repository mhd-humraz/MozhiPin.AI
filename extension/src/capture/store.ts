import { openDB, type DBSchema } from "idb";
import type { Language, Mode } from "../lib/utils";

export type Draft = {
  id: string;
  owner: string;
  tabId: number;
  host: string;
  title: string;
  mode: Mode;
  language: Language;
  started: number;
  confirmed?: number;
  zone: string;
  days: number;
  elapsed: number;
  bytes: number;
  state: "recording" | "ready" | "incomplete";
  reason?: string;
  session?: string;
  submitted?: boolean;
};
interface AudioDB extends DBSchema {
  drafts: { key: string; value: Draft };
  chunks: { key: [string, number]; value: Blob };
}
function connect() {
  return openDB<AudioDB>("mozhipin-capture", 1, {
    upgrade(db) {
      db.createObjectStore("drafts", { keyPath: "owner" });
      db.createObjectStore("chunks");
    },
  });
}
let connection: ReturnType<typeof connect> | undefined;
function db() {
  return (connection ??= connect());
}
const range = (id: string) =>
  IDBKeyRange.bound([id, 0], [id, Number.MAX_SAFE_INTEGER]);
export async function draft(owner: string) {
  return (await db()).get("drafts", owner);
}
export async function createDraft(data: Draft) {
  await (await db()).add("drafts", data);
}
export async function saveDraft(
  data: Draft,
  part?: { index: number; blob: Blob },
) {
  const tx = (await db()).transaction(["drafts", "chunks"], "readwrite");
  try {
    const previous = await tx.objectStore("drafts").get(data.owner);
    if (previous?.id !== data.id)
      throw Error("Recording expired or was discarded.");
    if (part)
      await tx.objectStore("chunks").add(part.blob, [data.id, part.index]);
    await tx.objectStore("drafts").put(data);
    await tx.done;
  } catch (error) {
    // A failing IndexedDB request also rejects tx.done. Drain it to prevent
    // an unhandled rejection without allowing a partial metadata commit.
    try {
      tx.abort();
    } catch {}
    await tx.done.catch(() => {});
    throw error;
  }
}
export async function clearDraft(data: Draft) {
  const tx = (await db()).transaction(["drafts", "chunks"], "readwrite");
  const current = await tx.objectStore("drafts").get(data.owner);
  if (current?.id === data.id) {
    await tx.objectStore("chunks").delete(range(data.id));
    await tx.objectStore("drafts").delete(data.owner);
  }
  await tx.done;
}
export async function readAudio(data: Draft) {
  const blobs = await (await db()).getAll("chunks", range(data.id));
  return new Blob(blobs, { type: "audio/webm;codecs=opus" });
}
export async function expireDrafts() {
  for (const item of await (await db()).getAll("drafts"))
    if (Date.now() - item.started >= 86400000) await clearDraft(item);
}
export async function recover(owner: string) {
  const item = await draft(owner);
  if (item?.state === "recording") {
    item.state = "incomplete";
    item.reason =
      "The browser or recorder closed unexpectedly. Check the recovered audio before processing.";
    await saveDraft(item);
  }
  return item;
}

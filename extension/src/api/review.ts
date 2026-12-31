import { API, api } from "./client";

export type Draft = {
  id: string;
  edition: number;
  state: string;
  stamp: number;
  model: string;
  error?: string;
  parameters: { batch?: number; digest?: string };
};
export type Source = {
  id: string;
  start_ms: number;
  end_ms: number;
  text: string;
};
export type Task = {
  id: string;
  title: string;
  description: string | null;
  assignee: string | null;
  priority: string | null;
  raw_deadline: string | null;
  confirmed_date: string | null;
  proposed_date: string | null;
  progress: string;
  overdue: boolean;
  history: {
    action: string;
    state: string;
    at: string;
    fields?: Record<string, string>;
    confirmed_date?: string;
  }[];
};
export type Output = {
  id: string;
  kind: string;
  label: string;
  question?: string;
  content: string;
  manual: boolean;
  revision_id: string;
  approval: string;
  validation: string;
  sources: Source[];
  task: Task | null;
};
export type Review = {
  session_id: string;
  title: string;
  mode: string;
  recorded_at: string;
  duration_ms: number;
  time_zone: string;
  revision_id: string;
  number: number;
  current: boolean;
  draft: Draft | null;
  history: Draft[];
  outputs: Output[];
  note: { body: string; version: number };
};
export type Change = (
  action: string,
  values?: Record<string, unknown>,
) => Promise<boolean>;
export function version(revision: string, draft: Draft | null) {
  return {
    expected_revision: revision,
    draft_id: draft?.id,
    stamp: draft?.stamp ?? 0,
  };
}
export function update(
  path: string,
  token: string,
  draft: Draft,
  o: Output,
  action: string,
  fields?: Record<string, unknown>,
) {
  return api(path + "/outputs/" + o.id, token, "PATCH", {
    ...version(o.revision_id, draft),
    action,
    ...fields,
  });
}
export async function download(
  path: string,
  token: string,
  r: Review,
  format: string,
  transcript: boolean,
) {
  const response = await fetch(API + path + "/export", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + token,
    },
    body: JSON.stringify({
      ...version(r.revision_id, r.draft),
      format,
      transcript,
    }),
    redirect: "error",
    cache: "no-store",
    signal: AbortSignal.timeout(120000),
  });
  if (!response.ok)
    throw Error(
      (await response.json()).message || "Refresh your review and try again.",
    );
  const url = URL.createObjectURL(await response.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = "MozhiPin-R" + r.number + "-v" + r.draft?.edition + "." + format;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

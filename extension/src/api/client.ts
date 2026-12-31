import type { Mode, Language } from "../lib/utils";
import { clearLogin } from "./session";
export const API = "https://127.0.0.1:8443/api/v1";
export type User = { id: string; username: string; retention_days: number };
export type Login = { token: string; expires_at: string; account: User };
export type Recording = {
  id: string;
  title: string;
  recorded_at: string;
  created_at: string;
  time_zone: string;
  language: Language;
  mode: Mode;
  state: string;
  source: string;
  source_host: string | null;
  interrupted: boolean;
  retention_until: string;
  consented_at: string;
  notice_version: string;
  media: null | {
    duration_ms: number;
    validated: boolean;
    format: string;
    codec: string;
    size_bytes: number;
    sample_rate: number;
    channels: number;
  };
};
const offline =
  "Cannot reach the local service. Start the API and check the HTTPS certificate.";
async function expire(token?: string) {
  if (token) await clearLogin(token);
}
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function api<T>(
  path: string,
  token?: string,
  method = "GET",
  body?: unknown,
  key?: string,
): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = "Bearer " + token;
  if (body) headers["Content-Type"] = "application/json";
  if (key) headers["Idempotency-Key"] = key;
  const res = await fetch(API + path, {
    method,
    body: body ? JSON.stringify(body) : undefined,
    headers,
    signal: AbortSignal.timeout(10000),
    redirect: "error",
    cache: "no-store",
  }).catch(() => {
    throw Error(offline);
  });
  if (res.status === 401) await expire(token);
  const data = await res.json().catch(() => null);
  if (!res.ok)
    throw new ApiError(
      res.status,
      data?.message || "Request failed. Please retry.",
    );
  if (data === null)
    throw Error("The local service returned an invalid response.");
  return data;
}
export function upload(
  id: string,
  file: File,
  token: string,
  progress: (value: number) => void,
  signal: AbortSignal,
) {
  return new Promise<Recording>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open(
      "PUT",
      API +
        "/sessions/" +
        id +
        "/media?format=" +
        file.name.split(".").pop()?.toLowerCase(),
    );
    xhr.responseType = "json";
    xhr.setRequestHeader("Authorization", "Bearer " + token);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) progress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onload = () => {
      if (xhr.status === 401) void expire(token);
      if (xhr.status === 200) resolve(xhr.response);
      else
        reject(Error(xhr.response?.message || "Upload failed. Please retry."));
    };
    xhr.onerror = () => reject(Error(offline));
    xhr.onabort = () => reject(Error("Transfer cancelled."));
    if (signal.aborted) {
      reject(Error("Transfer cancelled."));
      return;
    }
    signal.addEventListener("abort", () => xhr.abort(), { once: true });
    xhr.send(file);
  });
}

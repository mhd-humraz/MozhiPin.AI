import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs));
export const languages = {
  auto: "Auto-detect",
  en: "English",
  ml: "Malayalam · മലയാളം",
  mixed: "Mixed · English + Malayalam",
};
export type Mode = "academic" | "meeting";
export type Language = keyof typeof languages;
export type Preferences = {
  mode: Mode;
  language: Language;
  theme: "system" | "light" | "dark";
};
export function duration(ms: number) {
  const s = Math.round(ms / 1000);
  return s >= 3600
    ? Math.floor(s / 3600) + "h " + Math.floor((s % 3600) / 60) + "m"
    : s >= 60
      ? Math.floor(s / 60) + "m " + (s % 60) + "s"
      : ms > 0 && s === 0
        ? "< 1s"
        : s + "s";
}
export const date = (value: string, zone?: string) =>
  new Date(value).toLocaleString("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: zone,
  });
export const size = (bytes: number) =>
  bytes < 1048576
    ? (bytes / 1024).toFixed(1) + " KiB"
    : (bytes / 1048576).toFixed(1) + " MiB";
export function change(page: string) {
  location.hash = page;
}
export const describe = (error: unknown) =>
  error instanceof Error
    ? error.message
    : "Something went wrong. Please try again.";

export function clock(ms: number) {
  const s = Math.max(0, Math.floor(ms / 1000));
  return [Math.floor(s / 60), s % 60]
    .map((v) => String(v).padStart(2, "0"))
    .join(":");
}

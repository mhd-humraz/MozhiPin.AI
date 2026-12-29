import {
  GraduationCap,
  UsersRound,
  ArrowRight,
  UploadCloud,
  WifiOff,
  Server,
} from "lucide-react";
import type { ReactNode } from "react";
import { languages, type Language, type Mode } from "../lib/utils";
import { Button } from "./ui/button";

export function Brand() {
  return (
    <div className="brand">
      <img width="38" height="38" src="logo.svg" alt="" />
      <span>
        MozhiPin <b>AI</b>
      </span>
    </div>
  );
}
export function Connection({ online }: { online?: boolean }) {
  return (
    <span
      role="status"
      className={"connection " + (online === false ? "danger" : "")}
    >
      {online === false ? <WifiOff size={15} /> : <i />}
      {online === undefined
        ? "Checking service"
        : online
          ? "Local service online"
          : "Service offline"}
    </span>
  );
}
export function Notice({
  message,
  success = false,
}: {
  message?: string;
  success?: boolean;
}) {
  return message ? (
    <p
      role={success ? "status" : "alert"}
      className={success ? "notice good" : "notice danger"}
    >
      {message}
    </p>
  ) : null;
}
export function Offline() {
  return (
    <div className="panel empty">
      <Server />
      <h2>Local service unavailable</h2>
      <p>Start the API, check your HTTPS certificate, then reconnect.</p>
      <Button onClick={() => location.reload()}>Reconnect</Button>
    </div>
  );
}
export function Skeleton() {
  return (
    <div className="grid gap-4" aria-label="Loading" role="status">
      {[0, 1, 2].map((x) => (
        <div key={x} className="h-20 bg-soft rounded-xl animate-pulse" />
      ))}
    </div>
  );
}
export function ChooseMode({
  value,
  onChange,
}: {
  value: Mode;
  onChange: (v: Mode) => void;
}) {
  return (
    <fieldset>
      <legend>Session mode</legend>
      <div className="modes">
        {(["academic", "meeting"] as const).map((m) => (
          <label key={m} className={value === m ? "picked" : ""}>
            <input
              className="sr-only"
              type="radio"
              name="mode"
              checked={value === m}
              onChange={() => onChange(m)}
            />
            {m === "academic" ? <GraduationCap /> : <UsersRound />}
            {m}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
export function ChooseLanguage({
  value,
  onChange,
}: {
  value: Language;
  onChange: (v: Language) => void;
}) {
  return (
    <label>
      Language preference
      <select
        value={value}
        onChange={(e) => onChange(e.target.value as Language)}
      >
        {Object.entries(languages).map(([k, v]) => (
          <option key={k} value={k}>
            {v}
          </option>
        ))}
      </select>
    </label>
  );
}
export function Heading({
  title,
  sub,
  children,
}: {
  title: string;
  sub: string;
  children?: ReactNode;
}) {
  return (
    <div className="heading">
      <div>
        <h1>{title}</h1>
        <p>{sub}</p>
      </div>
      {children}
    </div>
  );
}
export function ImportLink() {
  return (
    <Button asChild>
      <a href="#import">
        <UploadCloud />
        Import recording
      </a>
    </Button>
  );
}
export function ArrowLink({
  href,
  children,
}: {
  href: string;
  children: ReactNode;
}) {
  return (
    <a className="textlink" href={"#" + href}>
      {children}
      <ArrowRight size={16} />
    </a>
  );
}
export function Wave() {
  return (
    <svg className="wave" viewBox="0 0 340 112" aria-hidden="true">
      {Array.from({ length: 57 }, (_, i) => {
        const h =
          4 +
          Math.abs(Math.sin(i * 2.54) + Math.cos(i * 0.67) * 0.65) *
            (12 + 35 * Math.sin((Math.PI * i) / 56) ** 2);
        return (
          <rect
            key={i}
            x={i * 6}
            y={56 - h / 2}
            width={3.7}
            height={h}
            rx={2}
            fill={i >= 36 ? "#14B8A6" : "#4F46E5"}
          />
        );
      })}
    </svg>
  );
}

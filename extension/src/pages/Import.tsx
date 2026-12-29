import { useEffect, useRef, useState, type FormEvent } from "react";
import { CloudUpload, FileAudio2, ShieldCheck, X } from "lucide-react";
import { api, upload, type User } from "../api/client";
import { chooseZone, zones } from "../lib/zones";
import { type Preferences, change, describe, size } from "../lib/utils";
import {
  ChooseMode,
  ChooseLanguage,
  Heading,
  Notice,
} from "../components/Common";
import { Button } from "../components/ui/button";

export function Import({
  token,
  prefs,
  user,
}: {
  token: string;
  prefs: Preferences;
  user: User;
}) {
  const [file, setFile] = useState<File>(),
    [title, setTitle] = useState(""),
    [zone, setZone] = useState(chooseZone);
  const [mode, setMode] = useState(prefs.mode),
    [language, setLanguage] = useState(prefs.language);
  const [consent, setConsent] = useState(false),
    [error, setError] = useState(""),
    [drag, setDrag] = useState(false);
  const [percent, setPercent] = useState<number>(),
    [days, setDays] = useState(String(user.retention_days));
  const input = useRef<HTMLInputElement>(null),
    previous = useRef({ payload: "", key: "" }),
    controller = useRef(new AbortController());
  const uploading = percent !== undefined;
  useEffect(() => () => controller.current.abort(), []);
  function choose(f?: File) {
    if (uploading) return;
    setConsent(false);
    setFile(undefined);
    setError("");
    previous.current = { payload: "", key: "" };
    if (!f) return;
    if (!/\.(mp3|wav|m4a|webm|mp4)$/i.test(f.name)) {
      setError("Choose an MP3, WAV, M4A, WebM or MP4 file.");
      return;
    }
    if (!f.size || f.size > 250 * 1024 * 1024) {
      setError("Choose a non-empty file up to 250 MiB.");
      return;
    }
    setFile(f);
    setTitle(f.name.replace(/\.[^.]+$/, "").slice(0, 160));
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || !consent || uploading) return;
    if (!title.trim()) {
      setError("Enter a session title.");
      return;
    }
    const recorded_at = new FormData(event.currentTarget).get("recorded_at");
    const body = {
      title,
      mode,
      language,
      time_zone: zone,
      recorded_at,
      consent,
      retention_days: Number(days),
      notice_version: "2",
    };
    const payload = JSON.stringify(body);
    if (previous.current.payload !== payload)
      previous.current = { payload, key: crypto.randomUUID() };
    setError("");
    setPercent(0);
    try {
      const { id } = await api<{ id: string }>(
        "/sessions",
        token,
        "POST",
        body,
        previous.current.key,
      );
      await upload(id, file, token, setPercent, controller.current.signal);
      change("session/" + id);
    } catch (e) {
      setError(describe(e) + " Any incomplete entry expires within 24 hours.");
    } finally {
      setPercent(undefined);
    }
  }
  return (
    <>
      <Heading
        title="Import recording"
        sub="Choose one permitted recording and confirm its details."
      />
      <form className="panel padded" onSubmit={submit}>
        <fieldset disabled={uploading} className="stack min-w-0">
          <input
            type="file"
            hidden
            ref={input}
            accept=".mp3,.wav,.m4a,.webm,.mp4"
            onChange={(e) => {
              choose(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          {file ? (
            <div className="flex items-center gap-3 bg-soft p-4 rounded-xl">
              <FileAudio2 className="accent shrink-0" />
              <div className="min-w-0 flex-1">
                <b className="truncate block">{file.name}</b>
                <small>{size(file.size)}</small>
              </div>
              <Button
                variant="ghost"
                type="button"
                size="icon"
                aria-label="Remove file"
                onClick={() => choose()}
              >
                <X />
              </Button>
            </div>
          ) : (
            <button
              type="button"
              className={"drop " + (drag ? "drag" : "")}
              onClick={() => input.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDrag(true);
              }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDrag(false);
                choose(e.dataTransfer.files[0]);
              }}
            >
              <CloudUpload />
              <span>
                Drop a recording here or <b>browse files</b>
              </span>
              <small>
                MP3, WAV, M4A, WebM, MP4 · Up to 60 minutes and 250 MiB
              </small>
            </button>
          )}
          <label>
            Session title
            <input
              required
              maxLength={160}
              placeholder="Give your session a title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </label>
          <div className="pair">
            <ChooseMode value={mode} onChange={setMode} />
            <ChooseLanguage value={language} onChange={setLanguage} />
          </div>
          <div className="pair">
            <label>
              Recording date and time
              <input type="datetime-local" name="recorded_at" required />
            </label>
            <label>
              Time zone
              <select value={zone} onChange={(e) => setZone(e.target.value)}>
                {zones.map((z) => (
                  <option key={z}>{z}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="privacy">
            <div className="flex items-center gap-2">
              <ShieldCheck size={18} />
              <b>Private local storage</b>
            </div>
            <p>
              The service validates your file locally. Transcription only starts
              when you select Process recording. The recording expires after the
              selected number of days from import.
            </p>
            <label className="inline-days">
              Keep for{" "}
              <input
                type="number"
                required
                min={1}
                max={365}
                value={days}
                onChange={(e) => {
                  setConsent(false);
                  setDays(e.target.value);
                }}
              />{" "}
              days
            </label>
            <label className="check">
              <input
                type="checkbox"
                checked={consent}
                disabled={!file}
                onChange={(e) => setConsent(e.target.checked)}
                required
              />
              I have permission to store and process this recording.
            </label>
          </div>
        </fieldset>
        <Notice message={error} />
        {uploading ? (
          <div className="mt-5" role="status">
            <b>
              {percent === 100
                ? "Validating the audio track…"
                : "Uploading · " + percent + "%"}
            </b>
            <progress max="100" value={percent} className="block w-full mt-2" />
            <p>Keep this tab open until validation finishes.</p>
          </div>
        ) : (
          <div className="flex justify-end flex-wrap gap-3 mt-5">
            <Button asChild variant="ghost">
              <a href="#dashboard">Cancel</a>
            </Button>
            <Button disabled={!file || !consent}>
              <CloudUpload />
              Save recording
            </Button>
          </div>
        )}
      </form>
    </>
  );
}

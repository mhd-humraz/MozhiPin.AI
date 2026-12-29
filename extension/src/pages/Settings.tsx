import { useState, type FormEvent } from "react";
import {
  ArrowLink,
  ChooseLanguage,
  ChooseMode,
  Heading,
  Notice,
} from "../components/Common";
import { Button } from "../components/ui/button";
import type { State } from "../hooks/state";
import { api, type User } from "../api/client";
import { describe, type Preferences } from "../lib/utils";

export function Settings({ state, page }: { state: State; page: string }) {
  const { prefs, save, user, login, setUser } = state;
  const [message, setMessage] = useState(""),
    [error, setError] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget,
      data = new FormData(form);
    setMessage("");
    setError("");
    try {
      if (page === "account") {
        if (data.get("password") !== data.get("repeat"))
          throw Error("The passwords do not match.");
        await api("/auth/password", login!.token, "POST", {
          current: data.get("current"),
          password: data.get("password"),
        });
        form.reset();
        setMessage("Password changed. Other logins have been revoked.");
      } else {
        setUser(
          await api<User>("/auth/me", login!.token, "PATCH", {
            retention_days: Number(data.get("days")),
          }),
        );
        setMessage("Default retention saved for new imports.");
      }
    } catch (e) {
      setError(describe(e));
    }
  }
  if (page === "settings")
    return (
      <>
        <Heading
          title="Settings"
          sub="Preferences are saved on this browser as you change them."
        />
        <section className="panel padded stack">
          <h2>Extension preferences</h2>
          <label>
            Appearance
            <select
              value={prefs.theme}
              onChange={(e) =>
                save({ theme: e.target.value as Preferences["theme"] })
              }
            >
              <option value="system">Use system theme</option>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </label>
          <div className="pair">
            <ChooseMode
              value={prefs.mode}
              onChange={(mode) => save({ mode })}
            />
            <ChooseLanguage
              value={prefs.language}
              onChange={(language) => save({ language })}
            />
          </div>
        </section>
        <div className="panel padded stack">
          <ArrowLink href="account">Manage account</ArrowLink>
          <ArrowLink href="privacy">Privacy and retention</ArrowLink>
        </div>
      </>
    );
  return (
    <>
      <Heading
        title={page === "account" ? "Account" : "Privacy and retention"}
        sub={"Signed in as " + user?.username}
      />
      <form onSubmit={submit} className="panel padded stack">
        {page === "account" ? (
          <>
            <h2>Change password</h2>
            <p>Use 12–128 characters. This signs out your other sessions.</p>
            <input
              hidden
              autoComplete="username"
              readOnly
              value={user?.username}
            />
            {["Current password", "New password", "Repeat new password"].map(
              (label, i) => (
                <label key={label}>
                  {label}
                  <input
                    type="password"
                    required
                    minLength={12}
                    maxLength={128}
                    name={["current", "password", "repeat"][i]}
                    autoComplete={i ? "new-password" : "current-password"}
                  />
                </label>
              ),
            )}
            <Button className="self-start">Change password</Button>
          </>
        ) : (
          <>
            <h2>Automatic deletion</h2>
            <p>
              Recordings stay on this computer. Set a default for new imports or
              change an individual session from its details page.
            </p>
            <label>
              Keep new recordings for (days)
              <input
                type="number"
                name="days"
                defaultValue={user?.retention_days}
                min="1"
                max="365"
                required
              />
            </label>
            <p>
              Choose 1 to 365 days. Expired sessions are hidden immediately and
              cleared while the local service is running. Incomplete uploads
              expire within 24 hours. Downloaded copies remain.
            </p>
            <Button className="self-start">Save retention</Button>
          </>
        )}
        <Notice message={message} success />
        <Notice message={error} />
      </form>
      <ArrowLink href="settings">Back to settings</ArrowLink>
    </>
  );
}

import { useState, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff, ShieldCheck } from "lucide-react";
import { Brand, Connection, Notice, Wave } from "../components/Common";
import { Button } from "../components/ui/button";
import { api, type Login as Session } from "../api/client";
import { describe } from "../lib/utils";

export function Login({ online }: { online?: boolean }) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [show, setShow] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const data = Object.fromEntries(new FormData(event.currentTarget));
    try {
      const login = await api<Session>("/auth/login", undefined, "POST", data);
      await chrome.storage.session.set({ login });
    } catch (e) {
      setError(describe(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="signin">
      <section className="panel">
        <div className="intro">
          <Brand />
          <div className="illustration">
            <Wave />
            <img src="logo.svg" alt="" />
          </div>
          <div>
            <h1>
              Every insight,
              <br />
              pinned to its source.
            </h1>
            <p>One private space for your lectures and meetings.</p>
          </div>
        </div>
        <form className="stack" onSubmit={submit}>
          <Connection online={online} />
          <div>
            <h1>Sign in</h1>
            <p>Use your local MozhiPin account.</p>
          </div>
          <label>
            Username
            <input
              name="username"
              required
              autoComplete="username"
              minLength={3}
              maxLength={40}
            />
          </label>
          <div className="relative">
            <label>
              Password
              <input
                name="password"
                type={show ? "text" : "password"}
                required
                minLength={12}
                maxLength={128}
                autoComplete="current-password"
                className="pr-12"
              />
            </label>
            <Button
              variant="ghost"
              size="icon"
              type="button"
              className="absolute right-1 bottom-0.5"
              aria-label={show ? "Hide password" : "Show password"}
              onClick={() => setShow(!show)}
            >
              {show ? <EyeOff /> : <Eye />}
            </Button>
          </div>
          <Notice
            message={
              error ||
              (online === false
                ? "Start the API and check its HTTPS certificate."
                : "")
            }
          />
          <Button disabled={busy || online === false}>
            {busy ? "Signing in…" : "Sign in"}
            <ArrowRight />
          </Button>
          <p className="flex gap-2 text-xs">
            <ShieldCheck size={16} className="shrink-0" />
            Accounts are created on this computer by the local operator.
          </p>
        </form>
      </section>
    </main>
  );
}

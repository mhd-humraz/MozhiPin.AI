import { useEffect, useState } from "react";
import { api, type Login, type User } from "../api/client";
import type { Preferences } from "../lib/utils";

const defaults: Preferences = {
  mode: "academic",
  language: "auto",
  theme: "system",
};
export function useApp() {
  const [prefs, setPrefs] = useState(defaults);
  const [login, setLogin] = useState<Login | null>();
  const [online, setOnline] = useState<boolean>();
  const [user, setUser] = useState<User>();
  useEffect(() => {
    let active = true;
    const load = async () => {
      const { preferences } = (await chrome.storage.local.get(
        "preferences",
      )) as { preferences?: Preferences };
      const { login } = (await chrome.storage.session.get("login")) as {
        login?: Login;
      };
      if (active) {
        setPrefs({ ...defaults, ...preferences });
        setLogin(login || null);
      }
    };
    const ping = () =>
      api("/health").then(
        () => setOnline(true),
        () => setOnline(false),
      );
    void load();
    void ping();
    const interval = setInterval(ping, 15000);
    chrome.storage.onChanged.addListener(load);
    return () => {
      active = false;
      clearInterval(interval);
      chrome.storage.onChanged.removeListener(load);
    };
  }, []);
  useEffect(() => {
    const media = matchMedia("(prefers-color-scheme: dark)");
    const update = () =>
      document.documentElement.classList.toggle(
        "dark",
        prefs.theme === "dark" || (prefs.theme === "system" && media.matches),
      );
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, [prefs.theme]);
  useEffect(() => {
    setUser(undefined);
  }, [login?.token]);
  useEffect(() => {
    let current = true;
    if (!login) return;
    const expire = setTimeout(
      () => chrome.storage.session.remove("login"),
      Math.max(0, Date.parse(login.expires_at) - Date.now()),
    );
    const refresh = () =>
      api<User>("/auth/me", login.token).then(
        (value) => {
          if (current) setUser(value);
        },
        () => {
          if (current) setOnline(false);
        },
      );
    void refresh();
    const timer = setInterval(refresh, 60000);
    return () => {
      current = false;
      clearTimeout(expire);
      clearInterval(timer);
    };
  }, [login?.token, online]);
  const save = (p: Partial<Preferences>) =>
    chrome.storage.local.set({ preferences: { ...prefs, ...p } });
  return { prefs, save, online, login, user, setUser };
}
export type State = ReturnType<typeof useApp>;

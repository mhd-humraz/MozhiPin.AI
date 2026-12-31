import { useEffect, useState } from "react";
import { api, type Login, type User } from "../api/client";
import type { Preferences } from "../lib/utils";
import { clearLogin, currentLogin } from "../api/session";

const defaults: Preferences = {
  mode: "academic",
  language: "auto",
  theme: "system",
};
export function useApp() {
  const [prefs, setPrefs] = useState(defaults);
  const [login, setLogin] = useState<Login | null>();
  const [online, setOnline] = useState<boolean>();
  const [profile, setProfile] = useState<{ token: string; user: User }>();
  const user =
    profile?.token === login?.token && profile?.user.id === login?.account.id
      ? profile?.user
      : undefined;
  const setUser = (value: User) => {
    if (login && value.id === login.account.id)
      setProfile({ token: login.token, user: value });
  };
  useEffect(() => {
    let active = true,
      version = 0;
    const load = async () => {
      const request = ++version;
      const { preferences } = (await chrome.storage.local.get(
        "preferences",
      )) as { preferences?: Preferences };
      const login = await currentLogin();
      if (active && request === version) {
        setPrefs({ ...defaults, ...preferences });
        setLogin(
          login && Date.parse(login.expires_at) > Date.now() ? login : null,
        );
        if (login && Date.parse(login.expires_at) <= Date.now())
          void clearLogin(login.token, true);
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
    let current = true;
    if (!login) return;
    const expire = setTimeout(
      () => void clearLogin(login.token, true),
      Math.max(0, Date.parse(login.expires_at) - Date.now()),
    );
    const refresh = () =>
      api<User>("/auth/me", login.token).then(
        (value) => {
          if (current && value.id === login.account.id)
            setProfile({ token: login.token, user: value });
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
  }, [login?.token, login?.expires_at, online]);
  const save = (p: Partial<Preferences>) =>
    chrome.storage.local.set({ preferences: { ...prefs, ...p } });
  return { prefs, save, online, login, user, setUser };
}
export type State = ReturnType<typeof useApp>;

import type { Login } from "./client";

// All extension pages and the MV3 worker share the extension Web Locks origin.
// An expired request from one page must not clear a newer sign-in in another.
const locked = <T>(action: () => Promise<T>) =>
  navigator.locks.request("mozhipin-login", action);

export async function currentLogin(): Promise<Login | undefined> {
  return (await chrome.storage.session.get("login")).login as Login | undefined;
}

export async function storeLogin(login: Login) {
  return locked(async () => {
    const current = await currentLogin();
    if (current && Date.parse(current.expires_at) > Date.now()) return false;
    await chrome.storage.session.set({ login });
    return true;
  });
}

export async function extendLogin(login: Login) {
  return locked(async () => {
    const current = await currentLogin();
    if (
      current?.token !== login.token ||
      current.account.id !== login.account.id
    )
      return false;
    await chrome.storage.session.set({ login });
    return true;
  });
}

export async function clearLogin(token: string, onlyExpired = false) {
  return locked(async () => {
    const current = await currentLogin();
    if (!current || current.token !== token) return false;
    if (onlyExpired && Date.parse(current.expires_at) > Date.now())
      return false;
    await chrome.storage.session.remove("login");
    return true;
  });
}

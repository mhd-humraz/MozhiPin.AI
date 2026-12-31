import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  History,
  CloudUpload,
  ListChecks,
  Settings2,
  ShieldCheck,
  UserRound,
  LogOut,
  Menu,
  ChevronRight,
  Sun,
  Moon,
  X,
} from "lucide-react";
import { api, ApiError } from "./api/client";
import { clearLogin } from "./api/session";
import { Brand, Connection, Offline, Skeleton } from "./components/Common";
import { Button } from "./components/ui/button";
import { useApp } from "./hooks/state";
import { Login } from "./pages/Login";
import { Actions } from "./pages/Actions";
import { Library } from "./pages/Library";
import { Details } from "./pages/Details";
import { Import } from "./pages/Import";
import { Settings } from "./pages/Settings";
import { Preview } from "./pages/Preview";
import "./style.css";

const nav = [
  ["dashboard", "Dashboard", LayoutDashboard],
  ["import", "Import recording", CloudUpload],
  ["history", "Session history", History],
  ["actions", "Action items", ListChecks],
  ["settings", "Settings", Settings2],
  ["account", "Account", UserRound],
  ["privacy", "Privacy & retention", ShieldCheck],
] as const;
function App() {
  const state = useApp(),
    { login, user, online, save } = state;
  const [route, setRoute] = useState(location.hash.slice(1) || "dashboard"),
    [menu, setMenu] = useState(false),
    [signoutNotice, setSignoutNotice] = useState("");
  const mainRef = useRef<HTMLElement>(null),
    navigationRef = useRef<HTMLElement>(null),
    menuButton = useRef<HTMLButtonElement>(null);
  const previousRoute = useRef(route);
  const [page, id] = route.split("/");
  const name =
    nav.find((n) => n[0] === page)?.[1] ||
    (page === "session"
      ? "Session details"
      : page === "preview"
        ? "Review recording"
        : "Dashboard");
  useEffect(() => {
    function navigate() {
      setMenu(false);
      setRoute(location.hash.slice(1) || "dashboard");
      window.scrollTo(0, 0);
    }
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);
  useEffect(() => {
    if (previousRoute.current !== route) {
      previousRoute.current = route;
      mainRef.current?.focus();
    }
  }, [route]);
  useEffect(() => {
    const mobile = matchMedia("(max-width: 900px)");
    const closeOnDesktop = () => {
      if (!mobile.matches) setMenu(false);
    };
    mobile.addEventListener("change", closeOnDesktop);
    return () => mobile.removeEventListener("change", closeOnDesktop);
  }, []);
  useEffect(() => {
    if (menu)
      navigationRef.current
        ?.querySelector<HTMLButtonElement>("button")
        ?.focus();
  }, [menu]);
  function closeMenu(restore = true) {
    setMenu(false);
    if (restore) requestAnimationFrame(() => menuButton.current?.focus());
  }
  useEffect(() => {
    document.title = (login ? name : "Sign in") + " · MozhiPin AI";
  }, [name, login]);
  async function logout() {
    if (!login) return;
    const token = login.token;
    setSignoutNotice("Signed out locally. Confirming server revocation…");
    await clearLogin(token);
    location.hash = "dashboard";
    try {
      await api("/auth/logout", token, "POST");
      setSignoutNotice("");
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setSignoutNotice("");
        return;
      }
      setSignoutNotice(
        "Signed out locally. The service could not confirm revocation; the old token expires on the server. No credential was retained here.",
      );
    }
  }
  if (login === undefined) return <Skeleton />;
  if (!login) return <Login online={online} notice={signoutNotice} />;
  const token = login.token;
  const content = !user ? (
    online === false ? (
      <Offline />
    ) : (
      <Skeleton />
    )
  ) : page === "preview" ? (
    <Preview owner={user.id} token={token} />
  ) : page === "import" ? (
    <Import token={token} prefs={state.prefs} user={user} />
  ) : page === "session" && id && /^[a-f\d-]{36}$/.test(id) ? (
    <Details id={id} token={token} />
  ) : page === "actions" ? (
    <Actions token={token} />
  ) : ["settings", "privacy", "account"].includes(page) ? (
    <Settings state={state} page={page} />
  ) : (
    <Library token={token} history={page === "history"} />
  );
  return (
    <div
      className="shell"
      onKeyDown={(e) => {
        if (!menu) return;
        if (e.key === "Escape") {
          e.preventDefault();
          closeMenu();
        }
        if (e.key === "Tab") {
          const items = navigationRef.current?.querySelectorAll<HTMLElement>(
            "a[href], button:not([disabled])",
          );
          if (!items?.length) return;
          const first = items[0],
            last = items[items.length - 1];
          if (e.shiftKey && document.activeElement === first) {
            e.preventDefault();
            last.focus();
          } else if (!e.shiftKey && document.activeElement === last) {
            e.preventDefault();
            first.focus();
          }
        }
      }}
    >
      <aside
        ref={navigationRef}
        id="workspace-navigation"
        className={menu ? "opened" : ""}
        role={menu ? "dialog" : undefined}
        aria-modal={menu ? true : undefined}
        aria-label={menu ? "Workspace navigation" : undefined}
      >
        <div className="flex justify-between items-center">
          <Brand />
          <Button
            className="mobile"
            variant="ghost"
            size="icon"
            aria-label="Close menu"
            onClick={() => closeMenu()}
          >
            <X />
          </Button>
        </div>
        <nav aria-label="Main navigation">
          {nav.map(([key, title, Icon], i) => (
            <div key={key}>
              {(i === 0 || i === 4) && (
                <p>{i === 0 ? "Workspace" : "Personal"}</p>
              )}
              <a
                href={"#" + key}
                aria-current={
                  page === key || (key === "history" && page === "session")
                    ? "page"
                    : undefined
                }
                onClick={() => menu && closeMenu(page === key)}
              >
                <Icon />
                {title}
              </a>
            </div>
          ))}
        </nav>
        <div className="profile">
          <a
            href="#account"
            onClick={() => menu && closeMenu(page === "account")}
          >
            <span className="avatar">
              {user?.username.slice(0, 1).toUpperCase()}
            </span>
            <div className="truncate">
              <b>{user?.username}</b>
              <small>Local account</small>
            </div>
          </a>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Sign out"
            title="Sign out"
            onClick={logout}
          >
            <LogOut />
          </Button>
        </div>
      </aside>
      {menu && (
        <div className="scrim" aria-hidden="true" onClick={() => closeMenu()} />
      )}
      <div className="min-w-0" inert={menu}>
        <button className="skipLink" onClick={() => mainRef.current?.focus()}>
          Skip to content
        </button>
        <header>
          <Button
            variant="ghost"
            size="icon"
            className="mobile"
            ref={menuButton}
            onClick={() => setMenu(true)}
            aria-label="Open menu"
            aria-expanded={menu}
            aria-controls="workspace-navigation"
          >
            <Menu />
          </Button>
          <div className="crumb">
            <span>Workspace</span>
            <ChevronRight size={15} />
            <b>{name}</b>
          </div>
          <Connection online={online} />
          <Button
            variant="outline"
            size="icon"
            aria-label="Switch theme"
            title="Switch between light and dark themes"
            onClick={() =>
              save({
                theme: document.documentElement.classList.contains("dark")
                  ? "light"
                  : "dark",
              })
            }
          >
            <Moon className="moon" />
            <Sun className="sun" />
          </Button>
        </header>
        <main
          ref={mainRef}
          tabIndex={-1}
          className={
            ["dashboard", "history", "actions", "session"].includes(page)
              ? ""
              : "narrow"
          }
          key={token + route}
        >
          {content}
        </main>
      </div>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);

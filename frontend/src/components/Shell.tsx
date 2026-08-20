import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useState } from "react";
import type { ConnectionStatus } from "../api";

export type ShellOutlet = {
  query: string;
};

type Props = {
  connection: ConnectionStatus | null;
  listMs: number | null;
  detailMs: number | null;
  namespaces: string[];
  selectedNamespace: string;
  onNamespaceChange: (ns: string) => void;
};

function IconHome() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M4 11.5 12 4l8 7.5" />
      <path d="M6 10.5V20h12v-9.5" />
    </svg>
  );
}
function IconSearch() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="11" cy="11" r="7" />
      <path d="M20 20l-3.2-3.2" />
    </svg>
  );
}
function IconChat() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M5 6h14v10H8l-3 3V6z" />
    </svg>
  );
}

export function Shell({
  connection,
  listMs,
  detailMs,
  namespaces,
  selectedNamespace,
  onNamespaceChange,
}: Props) {
  const location = useLocation();
  const [query, setQuery] = useState("");
  const reachable = connection?.reachable;
  const initial = (connection?.cluster_version || "S").slice(0, 1).toUpperCase();

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <NavLink to="/" className="brand" end>
          <span className="brand-mark" />
          <span className="brand-name">SRE Agent</span>
        </NavLink>
        <nav className="nav">
          <NavLink to="/" end>
            <IconHome />
            Dashboard
          </NavLink>
          <NavLink to="/rca">
            <IconSearch />
            RCA
          </NavLink>
          <NavLink to="/chat">
            <IconChat />
            Chat
          </NavLink>
        </nav>
        <div className="sidebar-foot">
          <a className="legacy-link" href="/legacy">
            Legacy UI
          </a>
        </div>
      </aside>
      <div className="shell-main">
        <header className="topbar">
          {location.pathname === "/" ? (
            <label className="search-field">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <circle cx="11" cy="11" r="7" />
                <path d="M20 20l-3.4-3.4" />
              </svg>
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search apps, namespaces, reasons…"
                aria-label="Search applications"
              />
            </label>
          ) : (
            <div className="search-field search-field-static">
              <span>{location.pathname === "/rca" ? "Root cause analysis" : "Cluster chat"}</span>
            </div>
          )}
          <div className="topbar-actions">
            {namespaces.length > 0 && (
              <select
                className="ns-select"
                aria-label="Namespace"
                value={selectedNamespace}
                onChange={(e) => onNamespaceChange(e.target.value)}
              >
                {namespaces.length > 1 && <option value="">All namespaces</option>}
                {namespaces.map((ns) => (
                  <option key={ns} value={ns}>
                    {ns}
                  </option>
                ))}
              </select>
            )}
            <div
              className={`conn-dot ${reachable ? "ok" : reachable === false ? "bad" : ""}`}
              title={`${connection?.mode || ""} · list ${listMs ?? "—"}ms · detail ${detailMs ?? "—"}ms`}
            />
            <div className="avatar" title={connection?.cluster_version || "cluster"}>
              {initial}
            </div>
          </div>
        </header>
        <main className="main">
          <Outlet context={{ query } satisfies ShellOutlet} />
        </main>
      </div>
    </div>
  );
}

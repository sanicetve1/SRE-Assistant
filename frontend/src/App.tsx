import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { getConnection, getInfo } from "./api";
import { Shell } from "./components/Shell";
import { ChatPage } from "./pages/ChatPage";
import { DashboardPage } from "./pages/DashboardPage";
import { RcaPage } from "./pages/RcaPage";
import "./styles.css";

function AppRoutes() {
  const [namespaces, setNamespaces] = useState<string[]>([]);
  const [selectedNamespace, setSelectedNamespace] = useState("");
  const [connection, setConnection] = useState<Awaited<ReturnType<typeof getConnection>> | null>(
    null
  );
  const [listMs, setListMs] = useState<number | null>(null);
  const [detailMs, setDetailMs] = useState<number | null>(null);
  const [nsReady, setNsReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [info, conn] = await Promise.all([getInfo(), getConnection()]);
        if (cancelled) return;
        setConnection(conn);
        const watch =
          (conn.watch_namespaces?.length ? conn.watch_namespaces : null) ||
          (Array.isArray(info.watch_namespaces) ? (info.watch_namespaces as string[]) : []);
        setNamespaces(watch);
        if (watch.length && !selectedNamespace) {
          setSelectedNamespace(watch[0]);
        }
        if (info.dashboard_probe_routes) {
          /* probe default handled in dashboard when user toggles */
        }
      } catch {
        /* connection banner shows later */
      } finally {
        if (!cancelled) setNsReady(true);
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const onNs = useCallback((ns: string) => {
    setSelectedNamespace(ns);
    setDetailMs(null);
  }, []);

  if (!nsReady) {
    return <div className="hint">Starting SRE Agent…</div>;
  }

  return (
    <Routes>
      <Route
        element={
          <Shell
            connection={connection}
            listMs={listMs}
            detailMs={detailMs}
            namespaces={namespaces}
            selectedNamespace={selectedNamespace}
            onNamespaceChange={onNs}
          />
        }
      >
        <Route
          index
          element={
            <DashboardPage
              namespace={selectedNamespace}
              setListMs={setListMs}
              setDetailMs={setDetailMs}
            />
          }
        />
        <Route path="chat" element={<ChatPage />} />
        <Route path="rca" element={<RcaPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter basename="/">
      <AppRoutes />
    </BrowserRouter>
  );
}

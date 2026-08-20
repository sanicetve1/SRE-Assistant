import { useCallback, useEffect, useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";
import {
  getAppDetail,
  getClusterHealth,
  getSummaryFlows,
  type AppFilter,
  type AppDetail,
  type AppListItem,
  type SummaryReport,
} from "../api";
import { AppTable } from "../components/AppTable";
import { AttentionFeed } from "../components/AttentionFeed";
import { Banners } from "../components/Banners";
import { IngressPanel } from "../components/IngressPanel";
import { InvestigationDrawer } from "../components/InvestigationDrawer";
import { CapacityStrip } from "../components/CapacityStrip";
import type { ShellOutlet } from "../components/Shell";

type Props = {
  namespace: string;
  setListMs: (ms: number | null) => void;
  setDetailMs: (ms: number | null) => void;
};

export function DashboardPage({ namespace, setListMs, setDetailMs }: Props) {
  const { query } = useOutletContext<ShellOutlet>();
  const [tab, setTab] = useState<"apps" | "cluster">("apps");
  const [filter, setFilter] = useState<AppFilter>("all");
  const [probe, setProbe] = useState(false);
  const [report, setReport] = useState<SummaryReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drawer, setDrawer] = useState<{ app: string; namespace: string } | null>(null);
  const [detail, setDetail] = useState<AppDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [cluster, setCluster] = useState<{
    checks?: Array<{ id?: string; name?: string; status?: string; detail?: string }>;
  } | null>(null);

  const loadList = useCallback(
    async (refresh = false) => {
      setLoading(true);
      setError(null);
      try {
        const { data, ms } = await getSummaryFlows({
          namespace: namespace || undefined,
          filter,
          probe,
          refresh,
        });
        setReport(data);
        setListMs(ms);
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
        setListMs(null);
      } finally {
        setLoading(false);
      }
    },
    [namespace, filter, probe, setListMs]
  );

  useEffect(() => {
    void loadList(false);
  }, [loadList]);

  useEffect(() => {
    if (tab !== "cluster") return;
    void getClusterHealth()
      .then(setCluster)
      .catch(() => setCluster(null));
  }, [tab]);

  const loadDetail = useCallback(
    async (app: string, ns: string) => {
      setDetailLoading(true);
      setDetailError(null);
      try {
        const { data, ms } = await getAppDetail({
          app,
          namespace: ns,
          filter,
          probe,
        });
        setDetail(data);
        setDetailMs(ms);
        setReport((prev) => {
          if (!prev) return prev;
          const apps = (prev.apps || []).map((row) => {
            if (row.app !== app || row.namespace !== ns) return row;
            const diag = data.diagnosis;
            const failing =
              diag?.root_cause && diag.root_cause !== "healthy"
                ? diag.failing_hop || row.failing_hop
                : (data.hops || []).find((h) => h.status === "fail" || h.status === "warn")?.id ||
                  null;
            const top =
              diag?.root_cause && diag.root_cause !== "healthy"
                ? diag.root_cause
                : (data.hops || []).find((h) => h.status === "fail" || h.status === "warn")?.detail ||
                  row.top_reason;
            return {
              ...row,
              overall_status: data.overall_status || row.overall_status,
              failing_hop: failing,
              top_reason: top,
              workload_kind: data.workload_kind ?? row.workload_kind,
              has_route: data.has_route ?? row.has_route,
            };
          });
          const summary: Record<string, number> = {};
          for (const a of apps) {
            const st = a.overall_status || "";
            if (st) summary[st] = (summary[st] || 0) + 1;
          }
          return { ...prev, apps, summary };
        });
      } catch (e) {
        setDetailError(e instanceof Error ? e.message : String(e));
        setDetailMs(null);
      } finally {
        setDetailLoading(false);
      }
    },
    [filter, probe, setDetailMs]
  );

  function openInvestigate(item: AppListItem) {
    setDrawer({ app: item.app, namespace: item.namespace });
    setDetail(null);
    void loadDetail(item.app, item.namespace);
  }

  const apps = report?.apps || [];
  const summary = report?.summary || {};
  const q = query.trim().toLowerCase();
  const visible = useMemo(
    () =>
      q
        ? apps.filter(
            (a) =>
              a.app.toLowerCase().includes(q) ||
              a.namespace.toLowerCase().includes(q) ||
              (a.top_reason || "").toLowerCase().includes(q)
          )
        : apps,
    [apps, q]
  );
  const failing = (summary.fail || 0) + (summary.warn || 0) + (summary.degraded || 0);
  const rcaPending = apps.filter((a) => (a.rca_pending_count || 0) > 0).length;
  const nsCap = (report?.namespace_platform || []).find((p) => p.namespace === namespace)?.capacity;
  const cap = nsCap || report?.cluster_capacity;

  return (
    <>
      <div className="dash-tabs">
        <button type="button" className={tab === "apps" ? "active" : ""} onClick={() => setTab("apps")}>
          Overview
        </button>
        <button type="button" className={tab === "cluster" ? "active" : ""} onClick={() => setTab("cluster")}>
          Cluster checks
        </button>
      </div>

      {tab === "apps" && (
        <div className="dash-grid">
          <div className="dash-main">
            <CapacityStrip
              namespace={namespace}
              cluster={report?.cluster_capacity}
              platforms={report?.namespace_platform}
            />
            <div className="metric-row">
              <article className="metric-card">
                <span>Applications</span>
                <strong>{apps.length}</strong>
                <em>{namespace || "all watched"}</em>
              </article>
              <article className="metric-card">
                <span>Needs review</span>
                <strong>{failing}</strong>
                <em>fail / warn / degraded</em>
              </article>
              <article className="metric-card">
                <span>RCA pending</span>
                <strong>{rcaPending}</strong>
                <em>kube incidents waiting</em>
              </article>
            </div>
            <IngressPanel ingress={report?.ingress_platform} />
            <Banners banners={report?.namespace_banners} />
            <section className="apps-card">
              <div className="apps-card-head">
                <div>
                  <h2>Applications</h2>
                  <p>{Object.entries(summary).map(([k, v]) => `${v} ${k}`).join(" · ") || "—"}</p>
                </div>
                <div className="toolbar">
                  <div className="filter-group">
                    {(["all", "failing", "routes", "demo"] as AppFilter[]).map((f) => (
                      <button
                        key={f}
                        type="button"
                        className={filter === f ? "active" : ""}
                        onClick={() => setFilter(f)}
                      >
                        {f.charAt(0).toUpperCase() + f.slice(1)}
                      </button>
                    ))}
                  </div>
                  <label className="probe">
                    <input type="checkbox" checked={probe} onChange={(e) => setProbe(e.target.checked)} />
                    Probe
                  </label>
                  <button type="button" className="btn primary" onClick={() => void loadList(true)} disabled={loading}>
                    Refresh
                  </button>
                </div>
              </div>
              <AppTable apps={visible} loading={loading} error={error} onInvestigate={openInvestigate} />
            </section>
          </div>
          <aside className="dash-side">
            <section className="cluster-card">
              <p>Cluster</p>
              <h3>{namespace || "watched namespaces"}</h3>
              <div className="cluster-card-meta">
                <span>{cap?.node_count ?? 0} node</span>
                <span>{(report?.namespace_platform || []).reduce((n, p) => n + (p.pod_count || 0), 0)} pods</span>
              </div>
            </section>
            <AttentionFeed apps={visible} onInvestigate={openInvestigate} />
          </aside>
        </div>
      )}

      {tab === "cluster" && (
        <div className="check-grid">
          {(cluster?.checks || []).map((c) => (
            <div className="check-card" key={c.id || c.name}>
              <div className="name">{c.name || c.id}</div>
              <span className={`status-badge ${c.status || "n/a"}`}>{c.status}</span>
              <div className="check-detail">{c.detail}</div>
            </div>
          ))}
          {!cluster?.checks?.length && <div className="hint">No cluster checks loaded.</div>}
        </div>
      )}

      {drawer && (
        <InvestigationDrawer
          appName={drawer.app}
          namespace={drawer.namespace}
          detail={detail}
          loading={detailLoading}
          error={detailError}
          onClose={() => setDrawer(null)}
          onRefreshDetail={() => void loadDetail(drawer.app, drawer.namespace)}
        />
      )}
    </>
  );
}

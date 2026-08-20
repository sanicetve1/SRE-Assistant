import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  agenticApproval,
  listRcaIncidents,
  runAgentic,
  runRca,
  type AppDetail,
} from "../api";
import { RcaPanel } from "./RcaPanel";
import { EnvironmentPanel, EventsPanel, RuntimePanel } from "./AppEnrichmentPanels";
import type { RcaIncident, RcaReport } from "../rca/types";

type Tab = "status" | "runtime" | "environment" | "events" | "rca";

type Props = {
  appName: string;
  namespace: string;
  detail: AppDetail | null;
  loading: boolean;
  error: string | null;
  onClose: () => void;
  onRefreshDetail: () => void;
};

export function InvestigationDrawer({
  appName,
  namespace,
  detail,
  loading,
  error,
  onClose,
  onRefreshDetail,
}: Props) {
  const navigate = useNavigate();
  const diag = detail?.diagnosis;
  const hops = detail?.hops || [];
  const agentic = detail?.agentic_diag;
  const [tab, setTab] = useState<Tab>("status");
  const [rca, setRca] = useState<RcaReport | null>(null);
  const [rcaLoading, setRcaLoading] = useState(false);
  const [rcaError, setRcaError] = useState<string | null>(null);
  const [incidents, setIncidents] = useState<RcaIncident[]>([]);
  const [incidentId, setIncidentId] = useState<string>("");

  useEffect(() => {
    setTab("status");
    setRca(null);
    setRcaError(null);
    setRcaLoading(false);
    setIncidents([]);
    setIncidentId("");
    void listRcaIncidents({ namespace, app: appName })
      .then((data) => {
        const rows = data.incidents || [];
        setIncidents(rows);
        const worthy = rows.find((r) => r.rca_worthy);
        setIncidentId((worthy || rows[0])?.event_key || "");
      })
      .catch(() => setIncidents([]));
  }, [appName, namespace]);

  async function onRunRca() {
    if (!incidentId) {
      setRcaError("No recorded incident for this app. Wait for a kube restart/replace, then refresh.");
      return;
    }
    setRcaLoading(true);
    setRcaError(null);
    setTab("rca");
    try {
      const { data } = await runRca({ incident_id: incidentId });
      setRca(data);
    } catch (e) {
      setRcaError(e instanceof Error ? e.message : String(e));
      setRca(null);
    } finally {
      setRcaLoading(false);
    }
  }

  async function onRunAgentic() {
    await runAgentic({ app: appName, namespace, filter: "all" });
    onRefreshDetail();
  }

  async function onApprove(decision: "approve" | "reject") {
    if (!agentic?.job_id) return;
    await agenticApproval(agentic.job_id, decision);
    onRefreshDetail();
  }

  function askInChat() {
    const prompt =
      detail?.investigate_prompt ||
      `Investigate ${appName} in ${namespace}` +
        (diag?.root_cause ? ` (cause: ${diag.root_cause})` : "");
    navigate("/chat", { state: { seed: prompt } });
  }

  const tabs: Array<{ id: Tab; label: string }> = [
    { id: "status", label: "Status" },
    { id: "runtime", label: "Runtime" },
    { id: "environment", label: "Environment" },
    { id: "events", label: "Events" },
    { id: "rca", label: incidents.length ? `RCA (${incidents.length})` : "RCA" },
  ];

  return (
    <>
      <div className="drawer-backdrop" onClick={onClose} />
      <aside className="drawer investigate-screen" role="dialog" aria-label="Investigation">
        <div className="drawer-head">
          <div className="investigate-head-main">
            <button type="button" className="btn" onClick={onClose}>
              Back
            </button>
            <div>
              <h2>{appName}</h2>
              <div className="ns">{namespace}</div>
            </div>
          </div>
          <div className="action-row">
            <button
              type="button"
              className="btn primary"
              onClick={() => void onRunRca()}
              disabled={!incidentId && incidents.length === 0}
            >
              {rcaLoading ? "Running RCA…" : "Run RCA"}
            </button>
            <button type="button" className="btn" onClick={onRunAgentic}>
              Agent analysis
            </button>
            <button type="button" className="btn" onClick={askInChat}>
              Ask in chat
            </button>
          </div>
        </div>
        <div className="investigate-tabs">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              className={tab === t.id ? "active" : ""}
              onClick={() => setTab(t.id)}
            >
              {t.label}
            </button>
          ))}
        </div>
        <div className="drawer-body">
          {loading && <div className="hint">Loading app detail…</div>}
          {error && <div className="hint">{error}</div>}
          {!loading && detail && tab === "status" && (
            <>
              {diag && (
                <div className="diagnosis-box">
                  <div className="panel-title">Diagnosis</div>
                  <div>
                    <strong>{diag.root_cause || "inconclusive"}</strong>
                    {diag.confidence != null && (
                      <span style={{ color: "var(--muted)" }}>
                        {" "}
                        · {(diag.confidence * 100).toFixed(0)}%
                      </span>
                    )}
                  </div>
                  {diag.summary && <div style={{ marginTop: 6 }}>{diag.summary}</div>}
                </div>
              )}
              {detail.change_context?.summary_line && (
                <div className="panel">
                  <div className="panel-title">What changed</div>
                  <div>{detail.change_context.summary_line}</div>
                </div>
              )}
              <div className="panel">
                <div className="panel-title">Hops</div>
                {hops.length === 0 && <div className="hint rca-empty">No hops in detail payload.</div>}
                {hops.map((h) => (
                  <div className="hop" key={h.id}>
                    <div className="hop-id">{h.id}</div>
                    <div>
                      <span className={`status-badge ${h.status}`}>{h.status}</span>
                      <div style={{ marginTop: 4 }}>{h.detail || h.label || ""}</div>
                    </div>
                  </div>
                ))}
              </div>
              {agentic && (
                <div className="panel">
                  <div className="panel-title">Agentic</div>
                  <div>Status: {agentic.status || "—"}</div>
                  {agentic.remediation_plan?.summary && (
                    <div style={{ marginTop: 6 }}>{agentic.remediation_plan.summary}</div>
                  )}
                  {agentic.status === "needs_approval" && (
                    <div className="action-row">
                      <button type="button" className="btn primary" onClick={() => onApprove("approve")}>
                        Approve
                      </button>
                      <button type="button" className="btn" onClick={() => onApprove("reject")}>
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              )}
            </>
          )}
          {!loading && detail && tab === "runtime" && <RuntimePanel enrichment={detail.enrichment} />}
          {!loading && detail && tab === "environment" && (
            <EnvironmentPanel enrichment={detail.enrichment} />
          )}
          {!loading && detail && tab === "events" && <EventsPanel enrichment={detail.enrichment} />}
          {!loading && detail && tab === "rca" && (
            <>
              <div className="panel">
                <div className="panel-title">Recorded incidents</div>
                {incidents.length === 0 && (
                  <div className="hint rca-empty">
                    None yet. Restarts and replacements stay here after hops go green (max 3).
                  </div>
                )}
                {incidents.length > 0 && (
                  <label className="rca-form">
                    Incident
                    <select value={incidentId} onChange={(e) => setIncidentId(e.target.value)}>
                      {incidents.map((inc) => (
                        <option key={inc.event_key} value={inc.event_key}>
                          {inc.occurred_at} · {inc.kube_reason} · {inc.classification}
                          {inc.old_pod && inc.new_pod && inc.old_pod !== inc.new_pod
                            ? ` · ${inc.old_pod} → ${inc.new_pod}`
                            : inc.old_pod
                              ? ` · ${inc.old_pod}`
                              : ""}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </div>
              <RcaPanel report={rca} loading={rcaLoading} error={rcaError} />
            </>
          )}
        </div>
      </aside>
    </>
  );
}

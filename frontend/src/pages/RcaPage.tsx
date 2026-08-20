import { useEffect, useMemo, useState } from "react";
import { RcaPanel } from "../components/RcaPanel";
import { getRcaStatus, runRca } from "../api";
import type { RcaReport, RcaRunRequest } from "../rca/types";

function defaultWindow(): { from: string; to: string } {
  const to = new Date();
  const from = new Date(to.getTime() - 6 * 60 * 1000);
  return { from: from.toISOString().slice(0, 19), to: to.toISOString().slice(0, 19) };
}

export function RcaPage() {
  const defaults = useMemo(() => defaultWindow(), []);
  const [indexes, setIndexes] = useState<string[]>(["app-logs-*"]);
  const [index, setIndex] = useState("app-logs-*");
  const [from, setFrom] = useState(defaults.from);
  const [to, setTo] = useState(defaults.to);
  const [namespace, setNamespace] = useState("");
  const [app, setApp] = useState("");
  const [pod, setPod] = useState("");
  const [report, setReport] = useState<RcaReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [runMs, setRunMs] = useState<number | null>(null);
  const [elkReady, setElkReady] = useState<boolean | null>(null);

  useEffect(() => {
    void getRcaStatus()
      .then((s) => {
        setElkReady(Boolean(s.elk_configured));
        const allow = s.index_allowlist?.length ? s.index_allowlist : ["app-logs-*"];
        setIndexes(allow);
        setIndex(allow[0]);
      })
      .catch(() => setElkReady(false));
  }, []);

  async function onRun(e: React.FormEvent) {
    e.preventDefault();
    const req: RcaRunRequest = {
      index: index.trim(),
      from: from.trim(),
      to: to.trim(),
      namespace: namespace.trim() || undefined,
      app: app.trim() || undefined,
      pod: pod.trim() || undefined,
    };
    setLoading(true);
    setError(null);
    try {
      const { data, ms } = await runRca(req);
      setReport(data);
      setRunMs(ms);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setReport(null);
      setRunMs(null);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="rca-page">
      <aside className="rca-form-col">
        <div className="panel">
          <div className="panel-title">Standalone RCA</div>
          <p className="rca-lead">
            Search an allowlisted ELK index and time window (max 2 hours). Catalog matches cite the
            log lines used. Kubernetes incident RCA is on Investigate.
          </p>
          {elkReady === false && (
            <div className="hint rca-empty">ELK_URL is not configured. Log search will report that honestly.</div>
          )}
          <form className="rca-form" onSubmit={(e) => void onRun(e)}>
            <label>
              Index
              <select value={index} onChange={(e) => setIndex(e.target.value)}>
                {indexes.map((idx) => (
                  <option key={idx} value={idx}>
                    {idx}
                  </option>
                ))}
              </select>
            </label>
            <label>
              From
              <input
                className="mono"
                value={from}
                onChange={(e) => setFrom(e.target.value)}
                required
              />
            </label>
            <label>
              To
              <input className="mono" value={to} onChange={(e) => setTo(e.target.value)} required />
            </label>
            <label>
              Namespace <span className="rca-opt">optional</span>
              <input value={namespace} onChange={(e) => setNamespace(e.target.value)} />
            </label>
            <label>
              App <span className="rca-opt">optional</span>
              <input value={app} onChange={(e) => setApp(e.target.value)} />
            </label>
            <label>
              Pod <span className="rca-opt">optional</span>
              <input className="mono" value={pod} onChange={(e) => setPod(e.target.value)} />
            </label>
            <div className="action-row">
              <button type="submit" className="btn primary" disabled={loading}>
                {loading ? "Running…" : "Run RCA"}
              </button>
              {runMs != null && <span className="rca-ms">{runMs} ms</span>}
            </div>
          </form>
        </div>
      </aside>
      <section className="rca-result-col">
        <RcaPanel report={report} loading={loading} error={error} />
      </section>
    </div>
  );
}

import type { AppEnrichment } from "../api";
import { CapBar } from "./CapBar";

export function RuntimePanel({ enrichment }: { enrichment?: AppEnrichment | null }) {
  if (!enrichment) {
    return <div className="hint rca-empty">Runtime metrics load with this app…</div>;
  }
  const am = enrichment.app_metrics;
  const pods = enrichment.pods || [];
  return (
    <>
      {enrichment.rollout?.detail && (
        <div className="panel">
          <div className="panel-title">Rollout</div>
          <div>
            {enrichment.rollout.kind ? `${enrichment.rollout.kind} · ` : ""}
            {enrichment.rollout.detail}
          </div>
        </div>
      )}
      <div className="panel">
        <div className="panel-title">Usage vs container limit</div>
        {am ? (
          <>
            <CapBar
              label="CPU"
              pct={am.cpu_pct}
              usage={am.cpu_usage}
              limit={am.cpu_limit}
              state={am.metrics_state}
            />
            <CapBar
              label="Mem"
              pct={am.mem_pct}
              usage={am.mem_usage}
              limit={am.mem_limit}
              state={am.metrics_state}
            />
            <div className="capacity-meta">{am.pod_count ?? 0} pod(s)</div>
          </>
        ) : (
          <div className="hint rca-empty">No live metrics for this scan.</div>
        )}
      </div>
      {pods.length > 0 && (
        <div className="panel">
          <div className="panel-title">Pods</div>
          {pods.map((p) => (
            <div className="pod-row" key={p.name}>
              <div>
                <span className="mono">{p.name}</span>
                <div className="capacity-meta">
                  {p.phase}
                  {p.ready ? " · ready" : " · not ready"}
                  {p.node ? ` · ${p.node}` : ""}
                </div>
              </div>
              <div>
                {(p.containers || []).map((c) => (
                  <div key={c.name} className="capacity-meta">
                    {c.name}
                    {c.cpu_pct != null ? ` · CPU ${c.cpu_pct}%` : ""}
                    {c.mem_pct != null ? ` · Mem ${c.mem_pct}%` : ""}
                    {(c.restarts || 0) > 0 ? ` · restarts ${c.restarts}` : ""}
                    {c.last_terminated ? ` · ${c.last_terminated}` : ""}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </>
  );
}

export function EnvironmentPanel({ enrichment }: { enrichment?: AppEnrichment | null }) {
  if (!enrichment) {
    return <div className="hint rca-empty">Environment loads with this app…</div>;
  }
  const share = enrichment.quota_share;
  const traffic = enrichment.traffic_posture;
  const resources = enrichment.resources || [];
  return (
    <>
      {share && (
        <div className="panel">
          <div className="panel-title">
            Quota share{share.quota_name ? ` · ${share.quota_name}` : ""}
          </div>
          {share.note && share.state !== "ok" ? (
            <div className="hint rca-empty">{share.note}</div>
          ) : (
            <>
              <CapBar
                label="CPU req"
                pct={share.cpu_pct}
                usage={share.cpu_request}
                limit={share.cpu_quota}
                state={share.state}
              />
              <CapBar
                label="Mem req"
                pct={share.mem_pct}
                usage={share.mem_request}
                limit={share.mem_quota}
                state={share.state}
              />
            </>
          )}
        </div>
      )}
      {traffic && (
        <div className="panel">
          <div className="panel-title">Traffic posture</div>
          <div>
            Ingress {traffic.ingress_mode || "unknown"} · Egress {traffic.egress_mode || "unknown"}
          </div>
          {traffic.note && <div className="capacity-meta">{traffic.note}</div>}
        </div>
      )}
      <div className="panel">
        <div className="panel-title">Resources</div>
        {resources.length === 0 && <div className="hint rca-empty">No resource inventory.</div>}
        {resources.map((g) => (
          <div className="resource-row" key={g.kind}>
            <strong>{g.kind}</strong>
            <span className="capacity-meta">
              {g.state && g.state !== "ok"
                ? g.note || g.state.replaceAll("_", " ")
                : (g.items || []).length
                  ? (g.items || [])
                      .slice(0, 6)
                      .map((i) => i.name)
                      .join(", ")
                  : "none"}
            </span>
          </div>
        ))}
      </div>
      {(enrichment.nodes || []).length > 0 && (
        <div className="panel">
          <div className="panel-title">Nodes</div>
          {(enrichment.nodes || []).map((n) => (
            <div key={n.name} className="capacity-meta">
              {n.name}
              {n.ready === false ? " · not ready" : ""}
              {(n.issues || []).length ? ` · ${n.issues?.join(", ")}` : ""}
            </div>
          ))}
        </div>
      )}
    </>
  );
}

export function EventsPanel({ enrichment }: { enrichment?: AppEnrichment | null }) {
  const events = enrichment?.events || [];
  if (!events.length) {
    return <div className="hint rca-empty">No recent events for this app.</div>;
  }
  return (
    <div className="panel">
      {events.slice(0, 12).map((e, i) => (
        <div className={`event-row ${e.type === "Warning" ? "warn" : ""}`} key={`${e.reason}-${i}`}>
          <span className="event-reason">{e.reason}</span>
          <span>{e.message}</span>
          {e.timestamp && <span className="capacity-meta">{e.timestamp}</span>}
        </div>
      ))}
    </div>
  );
}

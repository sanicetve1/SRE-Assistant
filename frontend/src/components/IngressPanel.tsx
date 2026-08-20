import type { IngressPlatform } from "../api";

export function IngressPanel({ ingress }: { ingress?: IngressPlatform | null }) {
  if (!ingress) return null;
  const status = ingress.status || "unknown";
  const meta = `${ingress.controllers ?? 0} controllers · ${ingress.router_pods_ready ?? 0}/${
    ingress.router_pods ?? 0
  } router pods · ${ingress.admitted_routes ?? 0} routes`;

  if (status === "healthy") {
    return (
      <div className="panel ingress-panel healthy">
        <div className="panel-title">Ingress</div>
        <div>
          <strong>Healthy</strong>
          <div style={{ color: "var(--muted)", marginTop: 2 }}>{meta}</div>
        </div>
      </div>
    );
  }

  if (status === "degraded") {
    return (
      <div className="panel ingress-panel degraded">
        <div className="panel-title">Shared ingress degradation</div>
        <div>
          Impact: {ingress.affected_apps ?? 0} apps · {ingress.affected_routes ?? 0} routes ·{" "}
          {ingress.affected_namespaces ?? 0} namespaces
        </div>
        {(ingress.evidence || []).length > 0 && (
          <>
            <div className="panel-title" style={{ marginTop: 8 }}>
              Evidence
            </div>
            <ul>
              {(ingress.evidence || []).slice(0, 6).map((e) => (
                <li key={e}>{e}</li>
              ))}
            </ul>
          </>
        )}
        {ingress.likely_cause && (
          <div style={{ marginTop: 8 }}>
            <span className="panel-title">Likely cause</span>
            <div>{ingress.likely_cause}</div>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="panel ingress-panel">
      <div className="panel-title">Ingress</div>
      <div>
        {status}: {ingress.detail || "unavailable"}
      </div>
    </div>
  );
}

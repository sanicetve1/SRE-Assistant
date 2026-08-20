import { useVirtualizer } from "@tanstack/react-virtual";
import { useRef } from "react";
import type { AppListItem } from "../api";

type Props = {
  apps: AppListItem[];
  onInvestigate: (app: AppListItem) => void;
  loading?: boolean;
  error?: string | null;
};

function StatusBadge({ status }: { status: string }) {
  const s = status || "n/a";
  const cls = ["pass", "fail", "warn", "degraded", "no_access", "unavailable"].includes(s)
    ? s
    : "n/a";
  return <span className={`status-badge ${cls}`}>{s}</span>;
}

function initials(name: string) {
  return name
    .split(/[-_\s]/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");
}

export function AppTable({ apps, onInvestigate, loading, error }: Props) {
  const parentRef = useRef<HTMLDivElement>(null);
  const rowVirtualizer = useVirtualizer({
    count: apps.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 72,
    overscan: 12,
  });

  if (error) return <div className="hint">Could not load apps: {error}</div>;
  if (loading && !apps.length) return <div className="hint">Loading application summary…</div>;
  if (!apps.length) return <div className="hint">No applications match this view.</div>;

  return (
    <div className="table-wrap">
      <div className="table-head">
        <div>Application</div>
        <div>Type</div>
        <div>Status</div>
        <div>Hop</div>
        <div>Reason</div>
        <div />
      </div>
      <div className="table-body" ref={parentRef}>
        <div style={{ height: `${rowVirtualizer.getTotalSize()}px`, width: "100%", position: "relative" }}>
          {rowVirtualizer.getVirtualItems().map((vRow) => {
            const app = apps[vRow.index];
            return (
              <div
                key={`${app.namespace}/${app.app}`}
                className="table-row"
                style={{
                  position: "absolute",
                  top: 0,
                  left: 0,
                  width: "100%",
                  transform: `translateY(${vRow.start}px)`,
                }}
              >
                <div className="app-cell">
                  <span className="app-avatar">{initials(app.app)}</span>
                  <span>
                    <strong>{app.app}</strong>
                    <small>{app.namespace}</small>
                  </span>
                </div>
                <div>{app.workload_kind || (app.has_route ? "Route" : "—")}</div>
                <div>
                  <StatusBadge status={app.overall_status} />
                  {(app.rca_pending_count || 0) > 0 && (
                    <div className="rca-pending-badge">
                      RCA {app.rca_pending_count}
                      {app.rca_latest_reason ? ` · ${app.rca_latest_reason}` : ""}
                    </div>
                  )}
                </div>
                <div>{app.failing_hop || "—"}</div>
                <div className="reason-cell" title={app.top_reason || ""}>
                  {(app.top_reason || "—").slice(0, 72)}
                  {(app.top_reason || "").length > 72 ? "…" : ""}
                </div>
                <div>
                  <button type="button" className="btn ghost" onClick={() => onInvestigate(app)}>
                    Open
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

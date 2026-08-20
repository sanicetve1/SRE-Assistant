import type { AppListItem } from "../api";

type Props = {
  apps: AppListItem[];
  onInvestigate: (app: AppListItem) => void;
};

export function AttentionFeed({ apps, onInvestigate }: Props) {
  const rows = apps
    .filter(
      (a) =>
        a.overall_status === "fail" ||
        a.overall_status === "warn" ||
        a.overall_status === "degraded" ||
        (a.rca_pending_count || 0) > 0
    )
    .slice(0, 8);

  return (
    <section className="side-card">
      <div className="side-card-head">
        <h3>Needs attention</h3>
      </div>
      {rows.length === 0 ? (
        <p className="quiet">No failing apps or pending RCA in this view.</p>
      ) : (
        <ol className="feed">
          {rows.map((app) => (
            <li key={`${app.namespace}/${app.app}`}>
              <button type="button" onClick={() => onInvestigate(app)}>
                <span className={`feed-dot ${app.overall_status || "n/a"}`} />
                <span>
                  <strong>{app.app}</strong>
                  <em>
                    {app.rca_latest_reason || app.top_reason || app.overall_status}
                  </em>
                </span>
              </button>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

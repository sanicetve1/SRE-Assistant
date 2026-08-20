import type { RcaEvidenceLine, RcaMatch, RcaReport } from "../rca/types";

type Props = {
  report: RcaReport | null;
  loading?: boolean;
  error?: string | null;
};

function severityClass(sev: string) {
  if (sev === "critical" || sev === "high") return "fail";
  if (sev === "medium") return "warn";
  return "info";
}

function HighlightedMessage({ line }: { line: RcaEvidenceLine }) {
  const span = line.matched_span;
  const msg = line.message || "";
  if (!span || !msg.includes(span)) {
    return <span>{msg}</span>;
  }
  const i = msg.indexOf(span);
  return (
    <>
      {msg.slice(0, i)}
      <mark className="rca-mark">{span}</mark>
      {msg.slice(i + span.length)}
    </>
  );
}

function EvidenceList({ lines, empty }: { lines: RcaEvidenceLine[]; empty: string }) {
  if (!lines.length) {
    return <div className="hint rca-empty">{empty}</div>;
  }
  return (
    <ul className="rca-evidence-list">
      {lines.map((line, idx) => (
        <li key={`${line.ts}-${idx}`} className="rca-log">
          <div className="rca-log-meta">
            <time className="mono">{line.ts}</time>
            {line.pod && <span className="mono">{line.pod}</span>}
            {line.pattern_id && <span className="rca-tag">{line.pattern_id}</span>}
          </div>
          <pre className="rca-log-msg">
            <HighlightedMessage line={line} />
          </pre>
        </li>
      ))}
    </ul>
  );
}

function MatchBlock({ match }: { match: RcaMatch }) {
  return (
    <section className="rca-match">
      <header className="rca-match-head">
        <span className={`status-badge ${severityClass(match.severity)}`}>{match.severity}</span>
        <h3>{match.title}</h3>
        <span className="rca-count">{match.count} hits</span>
      </header>
      <p className="rca-match-why">
        Cited log lines the engine used for this match
        {match.first_ts ? ` · first ${match.first_ts}` : ""}
      </p>
      <EvidenceList
        lines={match.evidence}
        empty="This match has no cited lines (invalid report)."
      />
    </section>
  );
}

export function RcaPanel({ report, loading, error }: Props) {
  if (loading) {
    return <div className="hint">Running investigate loop…</div>;
  }
  if (error) {
    return <div className="hint">{error}</div>;
  }
  if (!report) {
    return (
      <div className="hint rca-empty">
        Run RCA to load kube facts, catalog matches, and the log evidence used to name the cause.
      </div>
    );
  }

  const elkError = report.elk?.error;
  const hasMatches = (report.matches || []).some((m) => m.evidence?.length);

  return (
    <div className="rca-panel">
      <div className="diagnosis-box">
        <div className="panel-title">Conclusion</div>
        <div className="rca-verdict-row">
          <strong>{report.conclusion?.summary || report.verdict || "inconclusive"}</strong>
          {report.conclusion?.status && (
            <span
              className={`status-badge ${
                report.conclusion.status === "supported"
                  ? "fail"
                  : report.conclusion.status === "suspected"
                    ? "warn"
                    : "n/a"
              }`}
            >
              {report.conclusion.status}
            </span>
          )}
          {report.kube_reason && (
            <span className={`status-badge ${report.kube_reason === "unknown" ? "n/a" : "fail"}`}>
              kube {report.kube_reason}
            </span>
          )}
        </div>
        {report.kube_facts && (
          <div className="rca-facts">
            {[report.kube_facts.namespace, report.kube_facts.app].filter(Boolean).join(" / ")}
            {report.kube_facts.old_pod && report.kube_facts.new_pod && (
              <div className="mono">
                {report.kube_facts.old_pod} → {report.kube_facts.new_pod}
              </div>
            )}
            {report.kube_facts.classification && (
              <div>class {report.kube_facts.classification}</div>
            )}
            {report.window && (
              <div className="mono">
                window {report.window.from} … {report.window.to}
              </div>
            )}
          </div>
        )}
        {report.conclusion?.limitations?.length ? (
          <div className="rca-facts">{report.conclusion.limitations.join(" · ")}</div>
        ) : null}
        {report.elk && (
          <div className="rca-facts">
            ELK {report.elk.index} · {report.elk.hit_count} hits
            {elkError ? ` · ${elkError}` : ""}
          </div>
        )}
        {report.kibana_url && (
          <a className="rca-kibana" href={report.kibana_url} target="_blank" rel="noreferrer">
            Open same window in Kibana
          </a>
        )}
      </div>

      <div className="panel-title">Evidence</div>
      {elkError && !hasMatches && (
        <div className="hint rca-empty">No log evidence: {elkError}</div>
      )}
      {!elkError && !hasMatches && (
        <div className="hint rca-empty">
          No catalog match in this window. Kube reason stands; unmatched errors are below if any.
        </div>
      )}
      {(report.matches || []).map((m) => (
        <MatchBlock key={m.id} match={m} />
      ))}

      {!!report.other_errors?.length && (
        <section className="rca-match rca-other">
          <header className="rca-match-head">
            <span className="status-badge n/a">other</span>
            <h3>Other errors (not cited as RCA)</h3>
          </header>
          <EvidenceList lines={report.other_errors} empty="" />
        </section>
      )}

      {!!report.steps?.length && (
        <details className="rca-steps">
          <summary>Investigate loop steps</summary>
          <ol>
            {report.steps.map((s, i) => (
              <li key={i}>
                <span className="mono">{s.tool}</span> — {s.observation}
              </li>
            ))}
          </ol>
        </details>
      )}
    </div>
  );
}

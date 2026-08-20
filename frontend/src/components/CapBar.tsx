type Props = {
  label: string;
  pct: number | null | undefined;
  usage?: string | null;
  limit?: string | null;
  state?: string | null;
  free?: boolean;
};

function barClass(pct: number, free?: boolean) {
  const used = free ? 100 - pct : pct;
  if (used >= 90) return "crit";
  if (used >= 70) return "warn";
  return "ok";
}

export function CapBar({ label, pct, usage, limit, state, free }: Props) {
  if (state && state !== "ok") {
    return (
      <div className="cap-row">
        <span className="cap-label">{label}</span>
        <span className="cap-na">{state.replaceAll("_", " ")}</span>
      </div>
    );
  }
  if (pct == null) {
    return (
      <div className="cap-row">
        <span className="cap-label">{label}</span>
        <span className="cap-na">n/a</span>
      </div>
    );
  }
  const width = Math.min(Math.max(pct, 0), 100);
  const val =
    usage && limit
      ? `${usage} / ${limit} · ${pct}%${free ? " free" : ""}`
      : `${pct}%${free ? " free" : ""}`;
  return (
    <div className="cap-row">
      <span className="cap-label">{label}</span>
      <span className="cap-bar">
        <span className={`cap-fill ${barClass(pct, free)}`} style={{ width: `${width}%` }} />
      </span>
      <span className="cap-val">{val}</span>
    </div>
  );
}

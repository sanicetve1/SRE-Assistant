import type { NamespaceCapacity, NamespacePlatform } from "../api";

type Props = {
  namespace: string;
  cluster?: NamespaceCapacity | null;
  platforms?: NamespacePlatform[];
};

function cores(v?: number | null) {
  if (v == null) return "—";
  return v >= 10 ? `${Math.round(v)}` : v.toFixed(2).replace(/\.?0+$/, "");
}

function bytes(v?: number | null) {
  if (v == null) return "—";
  const gi = v / 1024 ** 3;
  if (gi >= 1) return `${gi >= 10 ? gi.toFixed(0) : gi.toFixed(1)}Gi`;
  return `${Math.round(v / 1024 ** 2)}Mi`;
}

function pct(req?: number | null, alloc?: number | null) {
  if (alloc == null || alloc <= 0) return 0;
  return Math.min(100, Math.max(0, ((req || 0) / alloc) * 100));
}

function Gauge({
  label,
  used,
  total,
  percent,
  tone,
}: {
  label: string;
  used: string;
  total: string;
  percent: number;
  tone: "cpu" | "mem";
}) {
  const r = 58;
  const c = 2 * Math.PI * r;
  const shown = Math.max(percent, percent > 0 ? 1.2 : 0);
  const dash = (shown / 100) * c;
  return (
    <div className={`cap-gauge ${tone}`}>
      <svg viewBox="0 0 160 160" aria-hidden="true">
        <circle className="cap-gauge-track" cx="80" cy="80" r={r} />
        <circle
          className="cap-gauge-fill"
          cx="80"
          cy="80"
          r={r}
          strokeDasharray={`${dash} ${c}`}
          transform="rotate(-90 80 80)"
        />
      </svg>
      <div className="cap-gauge-center">
        <strong>{percent.toFixed(1)}%</strong>
        <span>reserved</span>
      </div>
      <div className="cap-gauge-copy">
        <h3>{label}</h3>
        <p>
          <b>{used}</b> of {total}
        </p>
      </div>
    </div>
  );
}

export function CapacityStrip({ namespace, cluster, platforms }: Props) {
  const ns = (platforms || []).find((p) => p.namespace === namespace);
  const node = ns?.capacity || cluster;
  if (!node) return null;
  const reserved = namespace && ns?.capacity ? ns.capacity : cluster;
  const cpuPct = pct(reserved?.requested_cpu_cores, node.allocatable_cpu_cores);
  const memPct = pct(reserved?.requested_mem_bytes, node.allocatable_mem_bytes);
  const label = namespace || "watched namespaces";

  return (
    <section className="hero-card">
      <div className="hero-card-head">
        <div>
          <h2>Node capacity</h2>
          <p>
            {node.node_count ?? 0} node · full ring is allocatable ({cores(node.allocatable_cpu_cores)}{" "}
            CPU · {bytes(node.allocatable_mem_bytes)})
          </p>
        </div>
        <span className="chip">{label}</span>
      </div>
      <div className="cap-gauges">
        <Gauge
          label="CPU"
          used={cores(reserved?.requested_cpu_cores)}
          total={cores(node.allocatable_cpu_cores)}
          percent={cpuPct}
          tone="cpu"
        />
        <Gauge
          label="Memory"
          used={bytes(reserved?.requested_mem_bytes)}
          total={bytes(node.allocatable_mem_bytes)}
          percent={memPct}
          tone="mem"
        />
      </div>
      <div className="cap-legend">
        <span>
          <i className="cap-swatch used" />
          Reserved by {label}
        </span>
        <span>
          <i className="cap-swatch free" />
          Remaining on the node
        </span>
      </div>
      <p className="hero-note">Pod resource requests, not live usage.</p>
    </section>
  );
}

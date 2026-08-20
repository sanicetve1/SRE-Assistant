import type { NamespaceBanner } from "../api";

export function Banners({ banners }: { banners?: NamespaceBanner[] }) {
  if (!banners?.length) return null;
  return (
    <>
      {banners.map((b, i) => (
        <div
          key={`${b.namespace}-${b.title}-${i}`}
          className={`banner ${b.severity === "medium" ? "medium" : ""}`}
        >
          <div>
            <strong>{b.title}</strong> — {b.detail}
            <div style={{ fontSize: 12, color: "var(--muted)", marginTop: 4 }}>
              {b.affected_apps ?? 0} affected app(s)
              {b.affected_app_names?.length
                ? `: ${b.affected_app_names.slice(0, 5).join(", ")}`
                : ""}
            </div>
          </div>
        </div>
      ))}
    </>
  );
}

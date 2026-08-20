# Design tokens — React SRE UI

Enterprise slate dark. Table-first dashboard; no card farm on the app list.

## Color

| Token | Value | Use |
|-------|-------|-----|
| `--bg` | `#0b0f14` | Page background |
| `--panel` | `#141a22` | Panels, table header |
| `--panel-2` | `#1a222d` | Elevated surfaces |
| `--border` | `#2a3544` | Dividers |
| `--text` | `#e8eef4` | Primary text |
| `--muted` | `#8b9aab` | Secondary text |
| `--accent` | `#2dd4bf` | Primary actions / focus |
| `--accent-dim` | `#1a9e8f` | Hover |
| `--ok` | `#3ecf8e` | Pass / healthy |
| `--warn` | `#e6a23c` | Warn / degraded |
| `--fail` | `#e85d75` | Fail / critical |
| `--info` | `#5b9fd4` | Info chips |

## Typography

- UI: `"IBM Plex Sans", "Segoe UI", system-ui, sans-serif`
- Mono (commands): `"IBM Plex Mono", "Consolas", monospace`

## Layout rules

1. First paint = summary table (virtualized), not full app cards.
2. One investigation drawer for detail; do not mount 100 card trees.
3. Timing strip always visible when on Dashboard: `List Xmms · Detail Yms`.
4. Status badges: compact pills; no neon glow.
5. Ingress: compact when healthy; expand only when degraded.

# Phase C4 — LimitRange actual default/request/min/max values

> **Status:** PLANNED
> **Depends on:** none (independent of C1/C2/C3) — smallest, self-contained win
> **Unlocks:** the namespace panel's "LimitRange (defaults per container)" section becomes actually useful
> **Flag:** `APP_CARD_ENRICHMENT` / `DIAGNOSTIC_PLATFORM_CAUSES` (builds `enrich_ctx`; default `false`)

## Goal

Surface the **real** LimitRange values — `default`, `defaultRequest`, `min`, `max` per container — in the namespace panel. Today this is **SHALLOW**: `build_limitrange_group()` → `_limitrange_detail()` in `app/scanner/enrichment/namespace_guards.py` shows only the limit **types**:

```python
def _limitrange_detail(lr: dict) -> str | None:
    limits = (lr.get("spec", {}) or {}).get("limits", []) or []
    types = [l.get("type") for l in limits if l.get("type")]
    return ", ".join(types) if types else None     # e.g. "Container, Pod"
```

So the panel's "LimitRange (defaults per container)" section (already titled that way in `renderNamespacePlatformGroup`) shows `"Container, Pod"` — a label with no values. C4 makes it show the defaults an operator actually cares about, explaining pods that silently receive requests/limits they never set, or are rejected by namespace `min`/`max`.

## Current-state anchors

| Symbol | File | Today |
|--------|------|-------|
| `_limitrange_detail()` | `app/scanner/enrichment/namespace_guards.py` | returns only the joined `type` names |
| `build_limitrange_group()` | `app/scanner/enrichment/namespace_guards.py` | wraps `_limitrange_detail` via `_group_all` |
| `_build_namespace_platform_summary()` | `app/scanner/app_flows.py` | attaches `summary.limit_ranges = build_limitrange_group(reads.get("LimitRange"))` |
| `renderNamespacePlatformGroup("LimitRange (defaults per container)", ...)` | `app/web/static/index.html` (line ~1736) | renders the group via `renderResourceChips` |

## Steps

| Step | Component | Target path | Notes |
|------|-----------|-------------|-------|
| C4.1 | Detail builder | `app/scanner/enrichment/namespace_guards.py` | Rewrite `_limitrange_detail` to emit real values per `spec.limits[]` entry: for each `type`, show `default`/`defaultRequest`/`min`/`max` for `cpu`+`memory` (e.g. `"Container: req 100m/128Mi → lim 500m/512Mi (min 50m/64Mi, max 1/1Gi)"`) |
| C4.2 | (optional) richer items | `namespace_guards.py` | If a single detail string gets long, emit one `ResourceRef` per `type` (Container/Pod/PVC) so `renderResourceChips` shows a chip per scope |
| C4.3 | UI | `app/web/static/index.html` | `renderNamespacePlatformGroup` / `renderResourceChips` already render whatever detail is provided — no structural change; verify the longer detail wraps cleanly |

## Value mapping (LimitRangeItem → detail)

For each entry in `spec.limits[]`:

| LimitRange field | Meaning | Show as |
|------------------|---------|---------|
| `defaultRequest.{cpu,memory}` | request injected when a container sets none | `req <cpu>/<mem>` |
| `default.{cpu,memory}` | limit injected when a container sets none | `lim <cpu>/<mem>` |
| `min.{cpu,memory}` | floor; pod rejected below | `min <cpu>/<mem>` |
| `max.{cpu,memory}` | ceiling; pod rejected above | `max <cpu>/<mem>` |
| `type` | `Container` / `Pod` / `PersistentVolumeClaim` | chip / prefix label |

## UI additions

- No new renderer is needed — `renderNamespacePlatformGroup("LimitRange (defaults per container)", summary.limit_ranges)` already exists and calls `renderResourceChips`. C4 only enriches the `detail` string (and optionally splits into per-type `ResourceRef`s), so the panel immediately shows real values.
- This is an **ambient environment fact** → namespace panel only. It does not need an app-card chip (LimitRange is namespace-wide; it already only appears on a card via `filterPlatformForApp` when quota/limit is the cause).

## Out of scope

- A diagnosis cause for "pod rejected by LimitRange min/max" (candidate future item; PD7 in the platform-diagnosis backlog already reserves "LimitRange cause").
- Per-app LimitRange attribution.

## Test plan

`tests/platform_capacity/c4/`:

1. `_limitrange_detail` on a `Container` limit with `defaultRequest {cpu:100m, memory:128Mi}` + `default {cpu:500m, memory:512Mi}` → detail contains `req 100m/128Mi` and `lim 500m/512Mi`.
2. `min`/`max` present → detail includes `min .../...` and `max .../...`.
3. Only `type` present, no values → falls back gracefully (type name or "no defaults").
4. Empty `spec.limits` → group `not_used` (unchanged behavior).
5. Flags off → `summary.limit_ranges` unchanged / `None`.

## Acceptance criteria

- `pytest tests/platform_capacity/c4` green.
- Namespace panel "LimitRange (defaults per container)" shows real `default`/`defaultRequest`/`min`/`max` for cpu+memory, not just type names.
- Empty / missing LimitRange still shows "None configured".
- Flags off → byte-identical report.

# Platform Diagnosis Track (PD)

> **Status:** PD0–PD4 built and tested
> **Depends on:** D01–D07 diagnostic engine + DD1 scan-time diagnosis + AE enrichment reads (optional)
> **Does not replace:** Tier-1 app/runtime causes — it **adds** platform-layer root causes when enrichment/context data is available

## Why this track exists

App card enrichment (AE) shows platform metrics (NetworkPolicy, PDB, quotas, TLS, PVCs) on each card, but the deterministic engine only scored **13 Tier-1** app/runtime causes. Platform breaks were visible on the card but rarely became `root_cause` + remediation.

This track wires platform signals into `InvestigationSnapshot.platform` and adds **8 Tier-2 causes** scored when `DIAGNOSTIC_PLATFORM_CAUSES=true`.

## Flags

| Flag | Default | Requires | Effect |
|------|---------|----------|--------|
| `DASHBOARD_DIAGNOSIS` | `false` | — | Run engine at scan time |
| `DIAGNOSTIC_PLATFORM_CAUSES` | `false` | `DASHBOARD_DIAGNOSIS` for scan wiring | Score Tier-2 platform causes |
| `APP_CARD_ENRICHMENT` | `false` | optional | Richer platform snapshot from full enrichment |

When `DIAGNOSTIC_PLATFORM_CAUSES=false`, behavior is byte-identical to pre-PD (Tier-1 only).

## Phases

| Phase | Scope |
|-------|-------|
| **PD0** | `PlatformSnapshot` on `InvestigationSnapshot`, `build_platform_snapshot()`, fixtures |
| **PD1** | `rollout_stuck` + strengthened traffic/readiness/selector scorers |
| **PD2** | Tier-2 causes: quota, NP, PDB, PVC, secret, TLS, ServiceAccount |
| **PD3** | Two-pass scoring: platform causes preferred when pods OK but traffic/endpoints fail |
| **PD4** | Scanner wires platform snapshot into `build_scan_snapshot()` |

See [BUILD-ORDER.md](BUILD-ORDER.md) for step breakdown and gates.

## New root causes (Tier-2)

| Cause | Hop | Trigger |
|-------|-----|---------|
| `rollout_stuck` | workload | Updated < desired with running pods |
| `resource_quota_exceeded` | pods | Quota events / platform signal |
| `network_policy_blocked` | traffic | NP on app + traffic fail + healthy pods |
| `pdb_blocks_disruption` | workload | PDB + rollout/eviction events |
| `pvc_pending` | pods | Pending PVC / volume wait events |
| `secret_key_missing` | container | Secret key missing (distinct from ConfigMap) |
| `route_tls_misconfigured` | route | TLS/insecure route + traffic/route fail |
| `service_account_forbidden` | pods | SA RBAC / forbidden events |

## Test

```bash
pytest tests/platform_diagnosis tests/diagnostic tests/dashboard_diagnosis -q
```

## Live test (.env)

```env
DASHBOARD_DIAGNOSIS=true
DIAGNOSTIC_PLATFORM_CAUSES=true
APP_CARD_ENRICHMENT=true   # optional, richer platform signals
```

Rebuild/restart the app, open the dashboard, and confirm failing apps show platform root causes (not just hop failures).

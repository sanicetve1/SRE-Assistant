# Phase AE9 — Route/TLS + SCC + ServiceAccount

> **Status:** PASSED (2026-07-17)
> **Depends on:** AE8
> **Flag:** `APP_CARD_ENRICHMENT`

## Goal

- **Route/TLS** — from the app's Route object (termination, insecure edge, cert hints)
- **SCC** — from pod annotations (`openshift.io/scc`) on OCP
- **ServiceAccount** — SA each pod runs as + RoleBinding count in namespace

All with graceful `not_used` / `rbac_denied`.

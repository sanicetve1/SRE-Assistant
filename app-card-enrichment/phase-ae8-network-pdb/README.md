# Phase AE8 — NetworkPolicy + PodDisruptionBudget

> **Status:** PASSED (2026-07-17)
> **Depends on:** AE7
> **Flag:** `APP_CARD_ENRICHMENT` (default off)

## Goal

Add platform-scoped **NetworkPolicy** and **PDB** groups: policies that select this app's pods, and PDBs targeting this workload. States: `ok` / `not_used` / `rbac_denied` / `unavailable`.

## Steps

| Step | Path | Notes |
|------|------|-------|
| AE8.1 | `OCPClient.list_network_policies`, `list_pod_disruption_budgets` | networking.k8s.io + policy |
| AE8.2 | `platform_resources.py` | matchers + group builders |
| AE8.3 | `context.py`, `builder.py` | guarded reads once per namespace |

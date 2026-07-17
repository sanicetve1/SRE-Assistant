# Phase DD2 — Card report (frontend)

> **Status:** planned
> **Depends on:** DD1 (`diagnosis` attached to `AppFlowReport`)
> **Unlocks:** DD3 cache + scheduler
> **Flag:** none new — renders only when a card has `diagnosis`

## Goal

Render the deterministic verdict, the step-by-step hop trace, and the remediation plan directly on each failing app card in [app/web/static/index.html](../../app/web/static/index.html). Make chat the deeper-help path, seeded with the same diagnosis.

## Steps

| Step | Change | Notes |
|------|--------|-------|
| DD2.1 | Verdict line + hop trace | Root cause, confidence, status; reuse hop-tree visual, highlight `failing_hop` |
| DD2.2 | Remediation plan | Render `operator_actions` with copy buttons (reuse `.hop-cmd` copy pattern) |
| DD2.3 | CTA + chat seed | `needs_probe`/`inconclusive` → prominent Investigate CTA; pass `diagnosis` into `pendingDiagnosisSeed` |
| DD2.4 | Rebuild + checkpoint | Rebuild `ocp-agent:phase7`; first end-to-end UI test |

## Rendering rules

| `diagnosis.status` | Card shows |
|--------------------|-----------|
| `complete` | Full verdict + hop trace + remediation plan |
| `needs_probe` | Partial verdict + "Investigate for deeper analysis" CTA |
| `inconclusive` | "Could not determine automatically" + Investigate CTA |
| absent (`null`) | Existing card only (unchanged) |

## Out of scope

- Backend diagnosis logic (DD1)
- Caching / scheduling (DD3)
- LLM (DD4)

## Gate demo

1. A failing app with a `complete` diagnosis shows root cause + trace + copyable plan.
2. A `needs_probe`/`inconclusive` app shows the Investigate CTA.
3. Clicking Investigate carries the computed `diagnosis` into chat (LLM elaborates, does not recompute cold).
4. Healthy/passing apps and apps without `diagnosis` render exactly as before.

## Tests

Frontend is validated by the UI checkpoint (DD2.4) plus a served-HTML marker check (presence of new render hooks).

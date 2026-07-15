# Phase 15 — Manual test steps

## Prerequisites

- Phases 13–14 complete (14 optional for traffic insights)
- Multiple failing apps or shared-node scenario in sandbox

## Steps

1. Open **Dashboard → Cluster**
2. Confirm existing platform cards (operators, nodes, version)
3. **Correlations** section — shared node or shared symptom if applicable
4. **Namespace activity** — top Warning reasons for `sanicetve1-dev`
5. **Apps at risk** — lists `flow-broken`, etc.; click navigates to Apps tab
6. Click correlation insight — chat prompt or app highlight works

## API

```powershell
Invoke-RestMethod "http://localhost:8000/api/cluster/insights"
```

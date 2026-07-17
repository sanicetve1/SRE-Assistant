# DD1 — Passing criteria

- [ ] `AppFlowReport` has optional `diagnosis: dict | None = None` (default None)
- [ ] `build_scan_snapshot()` exists in `app/diagnostic/snapshot.py` and is pure (no I/O)
- [ ] `build_scan_snapshot()` maps pod status labels to `PodInfo.symptoms/phase/ready`
- [ ] `build_scan_snapshot()` maps app events to `EventInfo`
- [ ] `DASHBOARD_DIAGNOSIS` defaults to `false`; invalid value → `false`
- [ ] Scanner attaches `diagnosis` only when flag on; `None` when off
- [ ] Tier-1 fixture shapes → expected `root_cause` through the scanner snapshot path
- [ ] `pytest tests/dashboard_diagnosis/dd1` passes
- [ ] Full regression suite unchanged with flag off
- [ ] `/api/apps/flows` includes `diagnosis` field when flag on

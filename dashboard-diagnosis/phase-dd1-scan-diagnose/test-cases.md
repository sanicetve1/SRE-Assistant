# DD1 — Test cases

| ID | Case | Expected |
|----|------|----------|
| TC-DD1-01 | `AppFlowReport()` without diagnosis | `diagnosis is None` |
| TC-DD1-02 | `AppFlowReport(diagnosis={...})` round-trips | `model_dump()` includes `diagnosis` |
| TC-DD1-03 | `build_scan_snapshot()` on scaled-to-zero shape | `InvestigationSnapshot` with workload desired=0 |
| TC-DD1-04 | `build_scan_snapshot()` maps ImagePullBackOff pod | pod symptom present |
| TC-DD1-05 | `build_scan_snapshot()` maps events | `EventInfo` list populated |
| TC-DD1-06 | `diagnose(build_scan_snapshot(broken-config))` | `root_cause == config_key_missing` |
| TC-DD1-07 | `diagnose(build_scan_snapshot(scaled-zero))` | `root_cause == scaled_to_zero` |
| TC-DD1-08 | `diagnose(build_scan_snapshot(image-pull))` | `root_cause == image_pull` |
| TC-DD1-09 | `diagnose(build_scan_snapshot(healthy))` | `root_cause == healthy` / no failing hop |
| TC-DD1-10 | `DASHBOARD_DIAGNOSIS` unset | flag reads `false` |
| TC-DD1-11 | Scanner `_build_app` flag off | `report.diagnosis is None` |
| TC-DD1-12 | Scanner `_build_app` flag on, failing app | `report.diagnosis["root_cause"]` set |
| TC-DD1-13 | Full existing app-flow suite | still passes with flag off |

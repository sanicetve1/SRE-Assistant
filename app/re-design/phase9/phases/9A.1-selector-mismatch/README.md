# Phase 9A.1 — Service selector mismatch

## Goal

Detect when `Service.spec.selector` matches **zero** pods while a workload still expects replicas (or workload template labels differ).

## Integration

- Analyzer: `app/diagnostic/detectors.py` → `analyze_selector_match`
- Snapshot: `resources.selector_mismatch` (+ detail / selector / template labels)
- Scorer: strengthens existing `selector_mismatch` cause
- Scanner wires analysis into `_scan_diagnosis` resources
- Endpoints hop detail mentions mismatch when detected

## Pass criteria

- Explicit label mismatch → `root_cause=selector_mismatch` with confidence ≥ 0.9
- Scaled-to-zero must **not** be classified as selector mismatch
- No UI changes

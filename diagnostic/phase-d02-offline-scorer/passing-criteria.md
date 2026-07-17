# D02 — Passing criteria

- [x] `diagnose(snapshot)` returns Diagnosis for every Tier-1 fixture
- [x] `scaled_to_zero` sets operator action with correct oc kind (`sts` vs `deploy`)
- [x] Ambiguous snapshot sets `status=needs_probe` and non-null `next_probe`
- [x] After merging probe result into snapshot, second `diagnose` reaches `complete` (unit-simulated)
- [x] Healthy fixture does not invent a failure cause
- [x] No imports from diagnostic into `app/agent/nodes/*` yet
- [x] Full regression suite still green

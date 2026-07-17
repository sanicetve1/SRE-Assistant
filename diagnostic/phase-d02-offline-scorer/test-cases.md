# D02 — Test cases

| ID | Case | Expected |
|----|------|----------|
| TC-D02-01 | flow-broken-config | `config_key_missing`, confidence ≥ 0.85 |
| TC-D02-02 | flow-degraded-scaled-zero | `scaled_to_zero`, action contains `sts/` |
| TC-D02-03 | no-pods-deploy-zero | `scaled_to_zero`, action contains `deploy/` |
| TC-D02-04 | image-pull | `image_pull` |
| TC-D02-05 | flow-healthy | `healthy` or null root_cause, not a failure id |
| TC-D02-06 | endpoints fail, pods unknown | `needs_probe` → pods_list |
| TC-D02-07 | Simulate probe merge | Second diagnose completes |
| TC-D02-08 | desired>0 and 0 pods | Not `scaled_to_zero` |
| TC-D02-09 | Skip ok route/service | Active hop is first fail |
| TC-D02-10 | Catalog registry lists all Tier-1 ids | Stable set |

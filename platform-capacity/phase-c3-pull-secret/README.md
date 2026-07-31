# Phase C3 — Pull-secret / private-registry detection + diagnosis cause

> **Status:** PLANNED
> **Depends on:** none (independent of C1/C2) — reuses `referenced_names` + `build_resource_groups`
> **Unlocks:** a named root cause for `ImagePullBackOff` / `ErrImagePull` from private registries
> **Flag:** `APP_CARD_ENRICHMENT` (detail on Secret group) · `DIAGNOSTIC_PLATFORM_CAUSES` (engine cause)

## Goal

Detect when an app pulls from a **private registry** and flag a **missing or invalid pull secret**, so the engine can explain `ImagePullBackOff` / `ErrImagePull` instead of leaving it as a bare `image_pull` symptom. Today this is **WEAK**:

- `referenced_names()` in `app/scanner/enrichment/references.py` already collects `spec.imagePullSecrets` — but folds them into the generic `secrets` set with no distinction.
- `build_resource_groups` / `_secret_detail` in `app/scanner/enrichment/resources.py` have **no** special-casing of `type: kubernetes.io/dockerconfigjson` pull secrets, so a missing/wrong-type pull secret looks identical to any other secret.

## Current-state anchors

| Symbol | File | Today |
|--------|------|-------|
| `referenced_names()` | `app/scanner/enrichment/references.py` | `imagePullSecrets` → generic `secrets` set (line ~86) |
| `_secret_detail()` | `app/scanner/enrichment/resources.py` | shows `type · N keys`; no pull-secret logic |
| `build_resource_groups()` | `app/scanner/enrichment/resources.py` | builds Secret group by referenced names only |
| `PlatformSnapshot` | `app/diagnostic/types.py` | has `secret_key_missing`; **no** pull-secret field |
| `CauseId` | `app/diagnostic/types.py` | has `image_pull` (Tier-1); no pull-secret-specific cause |
| `build_platform_snapshot()` | `app/diagnostic/platform_snapshot.py` | sets `secret_key_missing` from event blob |
| `filterPlatformForApp()` | `app/web/static/index.html` | relevance gate for app-card platform chips |

## Steps

| Step | Component | Target path | Notes |
|------|-----------|-------------|-------|
| C3.1 | References | `app/scanner/enrichment/references.py` | `referenced_names()` returns an extra `"pull_secrets": set` (from `spec.imagePullSecrets`), in addition to keeping them in `secrets` for backward compat |
| C3.2 | Resource group | `app/scanner/enrichment/resources.py` | In `build_resource_groups`, evaluate each pull secret: **present + `type == kubernetes.io/dockerconfigjson`** → ok; **referenced but absent** → missing; **present but wrong type / empty `.dockerconfigjson`** → invalid. Encode in `_secret_detail` (e.g. `"pull secret · dockerconfigjson"` / `"pull secret MISSING"`) or a dedicated detail |
| C3.3 | Private-registry heuristic | `resources.py` (or a small helper) | An image is "private" when its registry host is not a well-known public one (`docker.io`, `quay.io`, `registry.redhat.io`, `gcr.io`, `ghcr.io`, `*.dkr.ecr.*`) — treat as private when a non-empty registry host prefix is present and not in the allowlist |
| C3.4 | Engine signal | `app/diagnostic/types.py` | Add `image_pull_secret_missing: bool = False` to `PlatformSnapshot`; add `"image_pull_secret_missing"` to `CauseId` |
| C3.5 | Snapshot builder | `app/diagnostic/platform_snapshot.py` | Set `image_pull_secret_missing` from the C3.2 Secret group state + event blob (`ImagePullBackOff`, `ErrImagePull`, `pull access denied`, `no basic auth credentials`) |
| C3.6 | Scorer | `app/diagnostic/catalog/causes_v2.py` | Add `_score_image_pull_secret_missing`, a `CauseEntry` (hop `container`, severity `high`, version 2), an actions entry, and a `CAUSE_PRIORITY` slot ahead of the generic `image_pull` |
| C3.7 | App-card UI | `app/web/static/index.html` | In `filterPlatformForApp`, surface the Secret group when `root_cause` is `image_pull_secret_missing`/`image_pull` or the event blob matches `/imagepullbackoff\|errimagepull\|no basic auth\|pull access denied/` |

## Schema additions (proposed)

```python
# references.py
{"configmaps": set, "secrets": set, "pvcs": set, "pull_secrets": set}

# types.py — PlatformSnapshot
image_pull_secret_missing: bool = False

# types.py — CauseId (append only)
"image_pull_secret_missing",
```

## Scorer sketch (matches causes_v2 style)

```python
def _score_image_pull_secret_missing(snapshot):
    plat = _platform(snapshot)
    blob = _event_blob(snapshot)
    pull_fail = "imagepullbackoff" in blob.replace(" ", "") or "errimagepull" in blob.replace(" ", "")
    if plat and plat.image_pull_secret_missing and pull_fail:
        return 0.93
    if pull_fail and ("no basic auth" in blob or "pull access denied" in blob):
        return 0.9
    return 0.0
```

## UI additions

- **App card only** (this is a per-app cause, not an ambient environment fact, so it does **not** go in the namespace panel): the Secret / pull-secret chip appears through `filterPlatformForApp` when the app has an image-pull failure. Chip detail reads e.g. "pull secret `my-registry` MISSING (dockerconfigjson)".

## Out of scope

- Registry reachability probing / auth validation against the live registry (future C7) — C3 only checks that a valid pull secret **exists and is the right type**.
- Namespace-panel rendering (pull secrets are per-app, not ambient).

## Test plan

`tests/platform_capacity/c3/` (+ a fixture under `tests/diagnostic/fixtures/`, e.g. `pd-image-pull-secret.json`, mirroring existing `pd-*` fixtures):

1. `referenced_names` returns `pull_secrets` from `spec.imagePullSecrets`.
2. Pull secret referenced but absent from `ctx.reads["Secret"]` → group flags "MISSING".
3. Pull secret present but `type != kubernetes.io/dockerconfigjson` → "invalid".
4. Private-registry heuristic: `myco.example.com/app:1` → private; `quay.io/app:1` / `docker.io/library/nginx` → public.
5. Fixture: pod `ImagePullBackOff` + private image + missing pull secret → `root_cause == "image_pull_secret_missing"`.
6. Healthy pull (secret present + right type) → scorer returns `0.0` (no false positive).
7. Flag off → no new cause, report unchanged.

## Acceptance criteria

- `pytest tests/platform_capacity/c3 tests/diagnostic` green.
- Private-registry pull with missing/invalid `dockerconfigjson` secret + `ImagePullBackOff`/`ErrImagePull` → `image_pull_secret_missing` root cause, ranked above generic `image_pull`.
- No false positive on public images or correctly-wired pull secrets.
- App card shows the pull-secret chip only on image-pull failure; namespace panel unchanged.
- Flags off → byte-identical report.

# Phase 11 — Manual test steps

## Prerequisites

1. Test pods deployed in `sanicetve1-dev`
2. Agent rebuilt: `docker compose --profile ocp up -d --build --force-recreate agent`
3. UI at `http://localhost:8000` — badge should say **Phase 11**

## M1 — Regression

```powershell
.\.venv\Scripts\python -m pytest tests -q
```

Expected: **130 passed**.

## M2 — Copy-paste commands (primary gate)

1. **New thread** in UI
2. Ask: **"which pod is failing in sanicetve1-dev?"**

**Expected:**

- Phase 8 report + Phase 9 playbook bullets
- Below the report: **Suggested commands** section
- Cards for actions like **Tail pod logs**, **Describe pod**, **List namespace events**
- Each card shows full `oc ...` command

3. Click **Copy** on the logs command
4. Paste into terminal — should be valid:

```bash
oc logs -n sanicetve1-dev test-crashloop --tail=50
```

## M3 — ImagePull pod

Ask: **"what is wrong with test-imagepull?"**

Expected: `oc describe pod -n sanicetve1-dev test-imagepull` (or similar)

## M4 — Phase 10 regression

Ask: **"Is anything unhealthy in sanicetve1-dev?"**

Expected: 2+ tool chips still work; answer also has suggested commands

## M5 — Math mode unchanged

`TOOL_PROVIDERS=mock-math` → no suggested commands section

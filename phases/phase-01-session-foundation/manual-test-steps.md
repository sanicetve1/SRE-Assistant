# Phase 1 — Manual Test Steps

Human verification checklist. Run after automated tests pass (or to debug when automated tests fail).

**Prerequisites:** Phase 1 code implemented; Python 3.12+; virtualenv active.

---

## Step 0 — Environment setup

```powershell
cd d:\Projects\OCP-Agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Copy environment template:

```powershell
Copy-Item .env.example .env
```

Verify `.env` contains:

```
SESSION_DB_PATH=./data/checkpoints.db
CURRENT_SCHEMA_VERSION=1
MESSAGES_RECENT_MAX=20
```

Create data directory:

```powershell
New-Item -ItemType Directory -Force -Path .\data
```

| Check | Expected |
|-------|----------|
| `pip install` succeeds | No errors |
| `.env` exists | Yes |

---

## Step 1 — Run automated tests

```powershell
pytest tests/phase01/ -v
```

| Check | Expected |
|-------|----------|
| Exit code | 0 |
| Tests passed | 9/9 |

Record results in [test-results.md](test-results.md).

---

## Step 2 — Turn 1 via CLI

```powershell
python scripts/run_phase1_turn.py --thread-id "anonymous:manual-001" --message "hello turn 1"
```

| Check | Expected |
|-------|----------|
| Exit code | 0 |
| Output includes `turn_count` | `1` |
| Output includes `schema_version` | `1` |
| Output includes placeholder assistant message | `[phase1] received: hello turn 1` or similar |
| Checkpoint file exists | `data/checkpoints.db` present |

---

## Step 3 — Turn 2 same thread

```powershell
python scripts/run_phase1_turn.py --thread-id "anonymous:manual-001" --message "hello turn 2"
```

| Check | Expected |
|-------|----------|
| `turn_count` | `2` |
| `messages_recent` length | ≥ 4 (user + assistant × 2 turns) |
| Prior message `"hello turn 1"` | Present in `messages_recent` |
| `iteration_count` | `0` (run scope reset) |

---

## Step 4 — Thread isolation

```powershell
python scripts/run_phase1_turn.py --thread-id "anonymous:manual-002" --message "different thread"
```

| Check | Expected |
|-------|----------|
| `turn_count` | `1` (not 3) |
| `messages_recent` | Only this thread's messages |

---

## Step 5 — Inspect checkpoint file

```powershell
Get-Item .\data\checkpoints.db | Select-Object Name, Length, LastWriteTime
```

| Check | Expected |
|-------|----------|
| File size after 3 turns | < 50 KB |
| LastWriteTime | Updated after Step 4 |

---

## Step 6 — Clean restart (optional)

```powershell
Remove-Item .\data\checkpoints.db
python scripts/run_phase1_turn.py --thread-id "anonymous:fresh" --message "clean start"
```

| Check | Expected |
|-------|----------|
| `turn_count` | `1` (not carrying over from prior threads) |

---

## Step 7 — No LLM verification

Confirm no LLM API key is required:

```powershell
# Ensure OPENAI_API_KEY is NOT set (or remove from .env temporarily)
Remove-Item Env:OPENAI_API_KEY -ErrorAction SilentlyContinue
pytest tests/phase01/ -v
```

| Check | Expected |
|-------|----------|
| Tests pass without API key | Yes |
| No network calls to OpenAI | Yes |

---

## Docker verification (primary path)

Phase 1 runs in local Docker with the `ocp-agent` naming convention. The named volume `ocp-agent-data` persists checkpoints across container runs.

| Resource | Name |
|----------|------|
| Image | `ocp-agent:phase1` |
| Compose project | `ocp-agent` |
| Volume | `ocp-agent-data` |
| Network | `ocp-agent-net` |

### D1 — Build the image

```powershell
docker compose build
```

| Check | Expected |
|-------|----------|
| Build succeeds | Image `ocp-agent:phase1` created |

### D2 — Run tests in container

```powershell
docker compose run --rm agent pytest tests/phase01/ -v
```

| Check | Expected |
|-------|----------|
| Tests | 10 passed |

### D3 — Two turns across separate containers

```powershell
docker compose run --rm agent python scripts/run_phase1_turn.py --thread-id "anonymous:docker-001" --message "hello turn 1"
docker compose run --rm agent python scripts/run_phase1_turn.py --thread-id "anonymous:docker-001" --message "hello turn 2"
```

| Check | Expected |
|-------|----------|
| Turn 1 | `turn_count=1`, 2 messages |
| Turn 2 (new container) | `turn_count=2`, 4 messages, turn 1 messages restored from volume |

### D4 — Reset Docker state (optional)

```powershell
docker volume rm ocp-agent-data
```

Next run starts with a fresh checkpoint database.

### D5 — Shell inside container (debug)

```powershell
docker compose run --rm agent bash
```

---

## Pass / fail summary

| Step | Description | Pass | Date | Notes |
|------|-------------|------|------|-------|
| 0 | Environment setup | PASS | 2026-07-14 | venv, Python 3.14.3 host |
| 1 | Automated tests | PASS | 2026-07-14 | 10/10 host |
| 2 | Turn 1 CLI | PASS | 2026-07-14 | turn_count=1 |
| 3 | Turn 2 same thread | PASS | 2026-07-14 | turn_count=2, 4 messages |
| 4 | Thread isolation | PASS | 2026-07-14 | Covered by TC-05 |
| 5 | Checkpoint file inspect | PASS | 2026-07-14 | data/checkpoints.db created |
| 6 | Clean restart | — | | Optional; not run |
| 7 | No LLM required | PASS | 2026-07-14 | No LLM deps installed |
| D1 | Docker build | PASS | 2026-07-14 | ocp-agent:phase1 |
| D2 | Docker tests | PASS | 2026-07-14 | 10/10 in container |
| D3 | Docker two-turn persistence | PASS | 2026-07-14 | Volume ocp-agent-data verified |

**All steps pass → Phase 1 complete.** Proceed to Phase 2 per [../BUILD-ORDER.md](../BUILD-ORDER.md).

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| `turn_count` stays 1 on turn 2 | `thread_id` mismatch or checkpoint not saving | Verify same `--thread-id`; check `SESSION_DB_PATH` |
| `ModuleNotFoundError: app` | Not in project root or PYTHONPATH | Run from repo root; `pip install -e .` if needed |
| SQLite permission error | `data/` dir missing | `New-Item -ItemType Directory -Force -Path .\data` |
| Tests pass but CLI fails | Different DB path in CLI vs tests | Align `SESSION_DB_PATH` in `.env` |

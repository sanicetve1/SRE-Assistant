# Phase 1 — Rollback Plan

How to undo Phase 1 if implementation fails, tests cannot pass, or you need to restart clean.

---

## When to rollback

- Session state does not persist across turns after multiple fix attempts
- Checkpoint corruption or migration errors block progress
- Architectural mismatch discovered — need to redesign state schema before continuing
- Decision to abandon custom graph for alternative approach (unlikely)

---

## Rollback levels

### Level 1 — Reset runtime data only (keep code)

Use when code is fine but checkpoint data is corrupted.

```powershell
# Stop any running processes using the DB
Remove-Item -Force -ErrorAction SilentlyContinue .\data\checkpoints.db
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue .\data\
```

Then re-run tests and manual steps from a clean state.

---

### Level 2 — Revert Phase 1 code (keep docs)

Use when implementation is wrong but phased docs are still valid.

**Delete or revert these paths:**

```
app/
scripts/run_phase1_turn.py
tests/phase01/
requirements.txt          # only if no other phases added deps yet
data/                     # runtime checkpoint dir
```

**Keep:**

```
phases/                   # all build documentation
Architecture-nodes.md
architecture.md
.env.example
```

---

### Level 3 — Full git revert (code + docs)

Use when Phase 1 commit should be entirely undone.

```powershell
# Find the Phase 1 commit
git log --oneline

# Revert the single Phase 1 implementation commit
git revert <commit-sha>
```

If Phase 1 was multiple commits, revert the range or reset to pre-Phase-1 tag (only if not pushed to shared remote).

**Warning:** Do not `git push --force` to main/master without explicit approval.

---

## Dependency cleanup

If rolling back Level 2 or 3, remove the Python venv and reinstall when restarting:

```powershell
Remove-Item -Recurse -Force .venv
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt   # when requirements.txt exists again
```

---

## Impact on later phases

| Phase | Impact of Phase 1 rollback |
|-------|--------------------------|
| Phase 2+ | Cannot start until Phase 1 is re-implemented and passing |
| Architecture docs | Unaffected — [Architecture-nodes.md](../../Architecture-nodes.md) remains valid |
| phases/ docs | Unaffected — update [test-results.md](test-results.md) to note rollback date |

Phase 1 has **no upstream dependencies**. Rolling back is safe — nothing else in the repo depends on it yet.

---

## Recovery procedure

After rollback, restart Phase 1 implementation:

1. Re-read [README.md](README.md) and [passing-criteria.md](passing-criteria.md)
2. Implement files in order: `state.py` → `session_store.py` → nodes → `graph.py`
3. Run TC-01 through TC-03 first (unit tests) before integration tests
4. Record results in [test-results.md](test-results.md)

---

## Rollback log

| Date | Level | Reason | Resolved by |
|------|-------|--------|-------------|
| — | — | Not yet rolled back | — |

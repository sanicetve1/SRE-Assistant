# Phase 4 — Manual verification (via the dev UI)

## 1. Start

```powershell
docker compose up -d --build
```

Open **http://localhost:8000** — badge reads
**"Phase 4 — LLM: gpt-4o-mini + session memory"**.

## 2. The Gate B conversation (same thread, in order)

1. `what is 5 plus 3?` → expect **8**.
2. `subtract 2 from that` → expect **6** ("that" resolved to 8).
3. `add 10 to the first result` → expect **18**.

Step 3 is the critical one: "first result" must resolve to **8** (turn 1),
not 6 (the most recent). The answer usually says so explicitly, e.g.
"Adding 10 to the first result (8) gives you 18."

## 3. Watch the memory grow (State tab)

After each turn check the **State** tab:

- `active_subjects` — newest first: after turn 3 expect `18, 6, 8`.
- `facts` — one per computation, each with `computed_by` (e.g. `add(a=5, b=3)`)
  and the source tool.

## 4. Verify the resolution in logs

```powershell
docker logs ocp-agent-phase4 2>&1 | Select-String "resolve_references|extracted"
```

Expect per turn:

- Turn 1: `no references (confidence=1.00)`
- Turns 2 and 3: `1 hint(s), confidence=0.90, top=result 8`
- Every turn: `save_session: extracted 1 fact(s), 1 subject(s)`

## 5. Memory survives restart

```powershell
docker compose restart
```

Same thread, ask `subtract 3 from the first result` → expect **5** (8 − 3).
The facts came back from the SQLite volume, not process memory.

## 6. Tests tab

**Run all** → 50 passed.

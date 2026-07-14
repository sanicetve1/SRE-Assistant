# Phase 5 — Manual verification (via the dev UI)

## 1. Start

```powershell
docker compose up -d --build
```

Open **http://localhost:8000** — badge reads
**"Phase 5 — LLM: gpt-4o-mini + memory + clarification"**.

## 2. The clarification conversation (new thread, in order)

1. `what is 5 plus 3?` → **8**
2. `what is 10 minus 4?` → **6**
3. `add 1 to the other result` → the agent must **ask**, not answer:
   "You could mean: result 8 (from turn 1); result 6 (from turn 2).
   Which one should I use?"
4. `the first one please` → **9** (8 + 1).

Step 3 should return near-instantly — no LLM call happens on a
clarification turn.

## 3. The no-memory case

Click **new thread**, then ask `subtract 2 from that` as the very first
message → expect "…I don't have a matching one in this session's memory…".

## 4. No false positives

On a thread with results, `subtract 2 from that` (single clear referent)
must NOT trigger clarification — it should just compute.

## 5. Verify in logs

```powershell
docker logs ocp-agent-phase5 2>&1 | Select-String "clarify|clarification"
```

Expect: `confidence 0.50 below threshold 0.60 -> clarify` followed by
`format_answer: clarification question issued` — with no agent_think or
run_tools lines between them.

## 6. State untouched by clarification

After step 3 above, the **State** tab still shows `active_subjects = [6, 8]`
and 2 facts — the ambiguous turn changed nothing.

## 7. Tests tab

**Run all** → 56 passed.

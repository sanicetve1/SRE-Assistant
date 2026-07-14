# Phase 3 — Manual verification (via the dev UI)

## 0. Prerequisite

`.env` in the project root contains a valid `OPENAI_API_KEY`. After editing
`.env`, the container must be **recreated** (not just restarted) to pick it up:

```powershell
docker compose up -d --force-recreate
```

## 1. Confirm LLM mode

Open **http://localhost:8000** — the header badge must read
**"Phase 3 — LLM: gpt-4o-mini"**. If it says "Phase 2 fallback", the key
was not picked up (see step 0).

## 2. Natural-language math (the Phase 3 gate)

1. Ask: `what is 5 plus 3?` → expect an answer containing **8**.
2. Ask: `what is 12 minus 7?` → expect **5**.
3. Verify the model used tools, not mental math:

```powershell
docker logs ocp-agent-phase3 2>&1 | Select-String "agent_think|run_tools"
```

Expect lines like `agent_think: requested 1 tool call(s): ['mock-math:add']`
followed by `run_tools: mock-math:add ok=True`.

## 3. Context follow-up

- Ask: `now subtract 2 from that result` → expect **6** (uses turn-1 answer
  from chat history; full entity memory arrives in Phase 4).

## 4. No-tool path

- Ask: `hello, what can you do?` → direct friendly answer, and the log shows
  `agent_think: ready to answer` with **no** `run_tools` line for that turn.

## 5. Tests still green

- **Tests** tab → **Run all** → 37 passed. (These use a FakeLLM; the run is
  free even though a real key is configured.)

## 6. Fallback mode still works

1. Comment out `OPENAI_API_KEY` in `.env`, then `docker compose up -d --force-recreate`.
2. Badge reads "Phase 2 fallback"; `add 5 3` still computes deterministically.
3. Restore the key and recreate again.

# Phase 2 — Manual verification (via the dev UI)

No command line needed beyond starting the container.

## 1. Start

```powershell
cd d:\Projects\OCP-Agent
docker compose up -d --build
```

Open **http://localhost:8000** in your browser.

## 2. Chat / tool execution

1. Type `add 5 3` and press Enter.
   - Expect the agent to reply **"add(5, 3) = 8"** with "turn 1".
2. Type `subtract 10 4`.
   - Expect **"subtract(10, 4) = 6"** with "turn 2" — proof the session persisted.
3. Type `7 + 2`.
   - Expect **"add(7, 2) = 9"** (infix form).
4. Type `which pod has failed?`.
   - Expect an echo reply ("received: …") — no LLM yet, non-commands pass through.

## 3. State tab (right panel)

- After the messages above, open **State**.
- Verify `turn_count` matches the number of messages you sent.
- Verify `messages_recent` contains your questions AND the computed answers.
- `schema_version` should be 1.

## 4. Tools tab

- Open **Tools**.
- Expect exactly two tools: `mock-math:add` and `mock-math:subtract`.
- Both should show a green **allowed** pill and category **read**.

## 5. Tests tab

- Open **Tests** and click **Run all**.
- Expect a green **PASSED (exit code 0)** with 30 tests in the output.
- **Phase 1** and **Phase 2** buttons run each suite individually.

## 6. Session survives a container restart

```powershell
docker compose restart
```

- Reload the page, keep the same thread id, send `add 1 1`.
- Open **State**: `turn_count` continues from where it was (the SQLite volume
  `ocp-agent-data` preserved the session).

## 7. New thread isolation

- Click **new thread** (top right) — a fresh thread id is generated.
- Send a message; **State** shows `turn_count: 1` (no bleed-over from the old thread).

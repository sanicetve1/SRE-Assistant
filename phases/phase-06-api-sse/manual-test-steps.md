# Phase 6 — Manual verification (via the dev UI)

## 1. Start

```powershell
docker compose up -d --build
```

Open **http://localhost:8000** — badge reads
**"Phase 6 — LLM: gpt-4o-mini + SSE streaming"**.

## 2. Watch the stream

Send `what is 5 plus 3?` and watch the agent bubble **before** the final
answer appears:

1. A progress row with chips: `thinking…` → `mock-math:add {"a":5,"b":3}` → `= 8`
2. Then the final answer: "5 plus 3 is 8."

This is the progressive UX Phase 6 delivers.

## 3. Clarification styling

After two results (`5+3` then `10-4`), ask `add 1 to the other result`.
Expect an amber **"needs clarification"** bubble (not a normal answer).

## 4. Refresh = resume, not reset

1. Run a few messages on thread `anonymous:ui-demo`.
2. Refresh the browser (F5).
3. Chat history reappears from the server.
4. Send another message — `turn_count` continues (does not restart at 1).

To start fresh: click **new thread** (generates a new `conversation_id`).

## 5. Tests tab

**Run all** → 67 passed.

## 6. Raw SSE (optional)

```powershell
$body = @{user_id="anonymous"; conversation_id="raw-sse"; message="add 5 3"} | ConvertTo-Json
Invoke-WebRequest -Uri http://localhost:8000/api/chat/stream -Method Post -ContentType "application/json" -Body $body
```

Expect `text/event-stream` body with `event: evidence`, `event: answer`,
`event: done` lines.

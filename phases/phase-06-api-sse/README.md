# Phase 6 — FastAPI + SSE streaming API

> **Depends on:** Phase 5 (clarification path) — PASSED 2026-07-14
> **Unlocks:** Phase 7 (OCP MCP provider swap)

## Goal

Replace the dev-only JSON chat endpoint with a **progressive SSE stream**
so the UI (and future dashboard) sees tools being called before the final
answer — same UX as the sequence diagram in `architecture.md`.

## In scope

| Component | File | Notes |
|-----------|------|-------|
| Event mapping | `app/web/events.py` | `graph.astream(updates)` → SSE events |
| SSE endpoint | `app/web/server.py` | `POST /api/chat/stream` |
| Request shape | `StreamChatRequest` | `conversation_id` + `user_id` → `thread_id = "{user_id}:{conversation_id}"` |
| UI streaming | `app/web/static/index.html` | Fetch reader; progress chips for thinking / tool_call / evidence |
| History restore | same | On page load, `/api/state` re-renders `messages_recent` so refresh matches server memory |
| Legacy JSON | `POST /api/chat` | Kept for scripts and quick checks |

## SSE event types

| Event | When | Payload |
|-------|------|---------|
| `thinking` | `agent_think` completes a reasoning step | `{iteration}` |
| `tool_call` | `agent_think` requested a tool | `{tool, args}` |
| `evidence` | `run_tools` produced a result | `{tool, ok, summary}` |
| `clarification` | `format_answer` on low-confidence resolution | `{question, candidates[]}` |
| `answer` | Final user-facing text | `{text}` |
| `done` | `save_session` persisted the turn | `{turn_count}` |
| `error` | Any node raised | `{message}` |

Deterministic (no-key) mode: `run_tools` → `save_session` skips
`format_answer`; `save_session` emits a fallback `answer` from
`messages_recent` before `done`.

## API

```http
POST /api/chat/stream
Content-Type: application/json

{
  "conversation_id": "ui-demo",
  "message": "what is 5 plus 3?",
  "user_id": "anonymous"
}
```

Response: `text/event-stream` with `event:` / `data:` frames.

The legacy endpoint remains:

```http
POST /api/chat
{"thread_id": "anonymous:ui-demo", "message": "add 5 3"}
```

## Out of scope

- OAuth / real `user_id` from tokens (Phase 1.5 / production auth layer).
- Dashboard UI (separate per `architecture.md`).
- OCP MCP tools (Phase 7).

## Run it

```powershell
docker compose up -d --build
# http://localhost:8000 — chat now streams progress chips before each answer
```

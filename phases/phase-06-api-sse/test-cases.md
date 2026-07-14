# Phase 6 — Test case specifications

Continues numbering from Phase 5 (TC-28..TC-33).

| ID | File | What it proves |
|----|------|----------------|
| TC-34 | `test_event_mapping.py` | Unit mapping from graph node updates to SSE events (6 functions) |
| TC-35 | `test_sse_endpoint.py` | HTTP `POST /api/chat/stream` for `add 5 3` returns evidence, answer, done |
| TC-36 | `test_sse_endpoint.py` | Same `conversation_id` across two stream calls → turn_count 1 then 2 |
| TC-37 | `test_sse_endpoint.py` | After two results, "add 1 to the other result" → clarification event with candidates, no answer event |
| TC-38 | `test_sse_endpoint.py` | Legacy `POST /api/chat` JSON endpoint still returns answer + turn_count |
| TC-39 | `test_sse_endpoint.py` | `GET /api/info` returns mode and providers |

Total: 11 test functions (67 with Phases 1–5).

## Run

```powershell
.\.venv\Scripts\python -m pytest tests/phase06 -v
.\.venv\Scripts\python -m pytest tests -q    # all 67
```

Or the **Tests** tab in the dev UI.

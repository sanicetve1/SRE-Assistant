# Phase 3 — Test case specifications

Continues numbering from Phase 2 (TC-10..TC-16). All run against a scripted
`FakeLLM` (`tests/phase03/fake_llm.py`) — zero API cost, fully offline.

| ID | File | What it proves |
|----|------|----------------|
| TC-17 | `test_llm_helpers.py` | `:` ↔ `__` tool-name sanitization; ToolSchema → OpenAI function format |
| TC-18 | `test_agent_think_loop.py` | Direct answer path: no tool calls, answer persisted, both mock tools were bound to the model |
| TC-19 | `test_agent_think_loop.py` | Full loop: tool call → `run_tools` → ToolMessage with result "8" in second prompt → final answer saved |
| TC-20 | `test_agent_think_loop.py` | Iteration cap (patched to 2): third tool request cut off, fallback answer surfaces gathered evidence |
| TC-21 | `test_agent_think_loop.py` | Model requests `multiply` (no policy rule) → denied by `run_tools`, "ERROR … default deny" fed back to model, graceful answer |
| TC-22 | `test_agent_think_loop.py` | Turn 2 prompt contains turn 1 user+assistant messages (session memory reaches the LLM) |

Total: 7 test functions (37 with Phases 1–2).

## Run

```powershell
.\.venv\Scripts\python -m pytest tests/phase03 -v
```

Or the **Tests** tab in the dev UI.

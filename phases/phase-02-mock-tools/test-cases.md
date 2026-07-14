# Phase 2 — Test case specifications

Continues numbering from Phase 1 (TC-01..TC-09).

| ID | File | What it proves |
|----|------|----------------|
| TC-10 | `tests/phase02/test_providers.py` | `MockMathProvider` lists `add`/`subtract` (category `read`); computes ints and decimals correctly |
| TC-11 | `tests/phase02/test_providers.py` | Registry namespaces tool IDs (`mock-math:add`), dispatches qualified calls, rejects unknown providers and bare (unnamespaced) IDs |
| TC-12 | `tests/phase02/test_policy.py` | Policy engine: allow-listed read tools pass; **default deny** for unknown tools; unnamespaced IDs denied; `write` category denied in this phase; explicit `scope: deny` honored; `filter_allowed` filters correctly |
| TC-13 | `tests/phase02/test_parse_command.py` | Command parser handles `add 5 3`, `SUBTRACT 10 4`, `5 + 3`, `10-4`, negatives/decimals; returns None for natural language |
| TC-14 | `tests/phase02/test_graph_phase2.py` | End-to-end: math command → tool executes → answer in `messages_recent`; `selected_tools` and `evidence_this_turn` populated before run-scope reset |
| TC-15 | `tests/phase02/test_graph_phase2.py` | Session persistence across tool turns (turn 1 add, turn 2 subtract, both answers retained); non-commands still echo |
| TC-16 | `tests/phase02/test_graph_phase2.py` | With an empty policy, a parsed tool call is **blocked in `run_tools`** — reported in the answer, never executed |

Total: 20 test functions across 4 files (30 with Phase 1).

## Run

```powershell
.\.venv\Scripts\python -m pytest tests/phase02 -v   # Phase 2 only
.\.venv\Scripts\python -m pytest tests -q           # everything
```

Or use the **Tests tab** in the dev UI at `http://localhost:8000`.

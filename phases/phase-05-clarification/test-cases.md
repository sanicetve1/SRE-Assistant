# Phase 5 — Test case specifications

Continues numbering from Phase 4 (TC-23..TC-27). All in
`tests/phase05/test_clarification.py`.

| ID | Test | What it proves |
|----|------|----------------|
| TC-28 | `test_ambiguous_other_asks_instead_of_guessing` | Two candidates + "the other result" → question lists result 8 and result 6; FakeLLM captured zero prompts (route bypassed the LLM) |
| TC-29 | `test_reference_without_memory_asks_for_specifics` | "that" on a fresh thread (confidence 0.3) → asks for the specific value; LLM bypassed |
| TC-30 | `test_no_tools_run_and_no_facts_extracted_when_clarifying` | Clarification turn adds no facts and reorders no subjects |
| TC-31 | `test_user_recovers_after_clarification` | Next-turn reply "the first one, add 1 to it" resolves via `ordinal_first` and completes (answer 9) |
| TC-32 | `test_confident_references_still_flow_to_tools` | 0.9-confidence "that" does NOT clarify — no false positives |
| TC-33 | `test_clarification_works_in_deterministic_mode_too` | Routing is in the shared graph; works with no LLM at all |

Total: 6 test functions (56 with Phases 1–4).

## Run

```powershell
.\.venv\Scripts\python -m pytest tests/phase05 -v
```

Or the **Tests** tab in the dev UI.

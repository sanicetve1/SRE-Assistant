"""TC-13: deterministic command parsing (Phase 2 agent_think stand-in)."""

from app.agent.nodes.parse_command import parse_math_command


def test_word_form():
    call = parse_math_command("add 5 3")
    assert call == {"tool": "mock-math:add", "args": {"a": 5.0, "b": 3.0}}

    call = parse_math_command("SUBTRACT 10 4")
    assert call == {"tool": "mock-math:subtract", "args": {"a": 10.0, "b": 4.0}}


def test_infix_form():
    assert parse_math_command("5 + 3")["tool"] == "mock-math:add"
    assert parse_math_command("10-4")["tool"] == "mock-math:subtract"


def test_negative_and_decimal_numbers():
    call = parse_math_command("add -2 3.5")
    assert call["args"] == {"a": -2.0, "b": 3.5}


def test_non_commands_return_none():
    assert parse_math_command("which pod has failed?") is None
    assert parse_math_command("add five three") is None
    assert parse_math_command("") is None

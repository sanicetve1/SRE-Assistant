"""TC-35..TC-39: POST /api/chat/stream end-to-end over HTTP."""

import json

import pytest
from fastapi.testclient import TestClient

from app.web.server import app

client = TestClient(app)


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in text.strip().split("\n\n"):
        if not block.strip():
            continue
        evt, data = "", {}
        for line in block.split("\n"):
            if line.startswith("event: "):
                evt = line[7:].strip()
            elif line.startswith("data: "):
                data = json.loads(line[6:])
        if evt:
            events.append((evt, data))
    return events


@pytest.fixture
def sse_thread():
    """Unique thread per test to avoid cross-test session bleed."""
    return f"anonymous:sse-{id(object())}"


def test_stream_math_emits_evidence_answer_done(sse_thread):
    """TC-35: deterministic turn streams tool progress then the final answer."""
    res = client.post(
        "/api/chat/stream",
        json={
            "user_id": "anonymous",
            "conversation_id": sse_thread.split(":", 1)[1],
            "message": "add 5 3",
        },
    )
    assert res.status_code == 200
    assert "text/event-stream" in res.headers["content-type"]

    kinds = [e[0] for e in _parse_sse(res.text)]
    assert "evidence" in kinds
    assert "answer" in kinds
    assert kinds[-1] == "done"


def test_stream_thread_id_persists_across_turns():
    """TC-36: conversation_id + user_id compose thread_id; turn_count increments."""
    conv = f"persist-{id(object())}"
    r1 = client.post(
        "/api/chat/stream",
        json={"user_id": "anonymous", "conversation_id": conv, "message": "add 1 1"},
    )
    done1 = [e for e in _parse_sse(r1.text) if e[0] == "done"][0]
    assert done1[1]["turn_count"] == 1

    r2 = client.post(
        "/api/chat/stream",
        json={"user_id": "anonymous", "conversation_id": conv, "message": "add 2 2"},
    )
    done2 = [e for e in _parse_sse(r2.text) if e[0] == "done"][0]
    assert done2[1]["turn_count"] == 2


def test_stream_clarification_event():
    """TC-37: ambiguous reference emits clarification, not answer."""
    conv = "clarify-sse"
    client.post(
        "/api/chat/stream",
        json={"user_id": "anonymous", "conversation_id": conv, "message": "add 5 3"},
    )
    client.post(
        "/api/chat/stream",
        json={"user_id": "anonymous", "conversation_id": conv, "message": "subtract 10 4"},
    )
    res = client.post(
        "/api/chat/stream",
        json={
            "user_id": "anonymous",
            "conversation_id": conv,
            "message": "add 1 to the other result",
        },
    )
    events = _parse_sse(res.text)
    kinds = [e[0] for e in events]
    assert "clarification" in kinds
    assert "answer" not in kinds
    clar = [e for e in events if e[0] == "clarification"][0]
    assert "Which one should I use?" in clar[1]["question"]
    assert len(clar[1]["candidates"]) >= 2


def test_json_chat_endpoint_still_works():
    """TC-38: legacy POST /api/chat kept for scripts and quick checks."""
    res = client.post(
        "/api/chat",
        json={"thread_id": f"anonymous:json-{id(object())}", "message": "add 2 2"},
    )
    assert res.status_code == 200
    body = res.json()
    assert "4" in body["answer"]
    assert body["turn_count"] == 1


def test_info_endpoint_reports_mode():
    """TC-39: /api/info exposes mode for the UI badge."""
    res = client.get("/api/info")
    assert res.status_code == 200
    data = res.json()
    assert data["mode"] in ("llm", "deterministic")
    assert "providers" in data

"""TC-41: OCP policy — allowlist, explicit deny, namespace scope."""

from app.tools.policy import ToolPolicyEngine
from app.tools.policy_rules import OCP_RULES


def _engine():
    return ToolPolicyEngine(OCP_RULES)


def test_allows_read_tools():
    eng = _engine()
    ok, _ = eng.check("ocp-mcp:pods_list", args={"namespace": "app-backend"})
    assert ok
    ok, _ = eng.check("ocp-mcp:pods_get", args={"name": "x", "namespace": "app-backend"})
    assert ok


def test_denies_mutating_tools():
    eng = _engine()
    ok, reason = eng.check("ocp-mcp:pods_delete", args={"name": "x", "namespace": "app"})
    assert not ok
    assert "explicitly denied" in reason

    ok, _ = eng.check("ocp-mcp:pods_exec", args={})
    assert not ok


def test_denies_unlisted_mutating_tool():
    eng = _engine()
    ok, reason = eng.check("ocp-mcp:some_unknown_write_tool", args={})
    assert not ok
    assert "no policy rule" in reason


def test_namespace_scope(monkeypatch):
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", ["app-backend", "app-frontend"])
    eng = _engine()
    ok, _ = eng.check("ocp-mcp:pods_list", args={"namespace": "app-backend"})
    assert ok
    ok, reason = eng.check("ocp-mcp:pods_list", args={"namespace": "kube-system"})
    assert not ok
    assert "WATCH_NAMESPACES" in reason

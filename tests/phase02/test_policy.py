"""TC-12: ToolPolicyEngine — default deny, category gating."""

from app.tools.policy import ToolPolicyEngine
from app.tools.policy_rules import PolicyRule


def test_allows_rules_in_read_category():
    policy = ToolPolicyEngine()
    allowed, reason = policy.check("mock-math:add")
    assert allowed, reason
    allowed, _ = policy.check("mock-math:subtract")
    assert allowed


def test_default_deny_for_unknown_tools():
    policy = ToolPolicyEngine()
    allowed, reason = policy.check("mock-math:multiply")
    assert not allowed
    assert "default deny" in reason

    allowed, _ = policy.check("ocp-mcp:pods_delete")
    assert not allowed


def test_denies_unnamespaced_ids():
    policy = ToolPolicyEngine()
    allowed, reason = policy.check("add")
    assert not allowed
    assert "not namespaced" in reason


def test_denies_disallowed_categories():
    rules = [
        PolicyRule(
            provider="mock-math", tool="wipe", category="write", scope="cluster", namespaces=[]
        )
    ]
    policy = ToolPolicyEngine(rules)
    allowed, reason = policy.check("mock-math:wipe")
    assert not allowed
    assert "category 'write'" in reason


def test_explicit_deny_scope():
    rules = [
        PolicyRule(
            provider="mock-math", tool="add", category="read", scope="deny", namespaces=[]
        )
    ]
    policy = ToolPolicyEngine(rules)
    allowed, reason = policy.check("mock-math:add")
    assert not allowed
    assert "explicitly denied" in reason


def test_filter_allowed():
    policy = ToolPolicyEngine()
    result = policy.filter_allowed(
        ["mock-math:add", "mock-math:multiply", "ocp-mcp:pods_get"]
    )
    assert result == ["mock-math:add"]

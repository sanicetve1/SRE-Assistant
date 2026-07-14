"""ToolPolicyEngine — default deny. A tool runs only with a matching rule
in an allowed category. Namespace scope enforced for OCP tools.
"""

import logging

from app import config as app_config
from app.tools.policy_rules import (
    ALLOWED_CATEGORIES,
    OCP_RULES,
    PHASE2_RULES,
    PolicyRule,
)
from app.tools.registry import SEPARATOR

logger = logging.getLogger(__name__)


def build_policy_engine() -> "ToolPolicyEngine":
    """Select rules based on registered providers."""
    if "ocp-mcp" in app_config.TOOL_PROVIDERS:
        return ToolPolicyEngine(OCP_RULES)
    return ToolPolicyEngine(PHASE2_RULES)


class ToolPolicyEngine:
    def __init__(self, rules: list[PolicyRule] | None = None) -> None:
        self._rules = rules if rules is not None else PHASE2_RULES

    def _find_rule(self, provider: str, tool: str) -> PolicyRule | None:
        for rule in self._rules:
            if rule["provider"] in (provider, "*") and rule["tool"] in (tool, "*"):
                return rule
        return None

    def check(
        self,
        qualified_name: str,
        thread_id: str = "-",
        args: dict | None = None,
    ) -> tuple[bool, str]:
        """Return (allowed, reason). Unknown tools are denied by default."""
        if SEPARATOR not in qualified_name:
            return False, f"tool ID '{qualified_name}' is not namespaced"
        provider, tool = qualified_name.split(SEPARATOR, 1)

        rule = self._find_rule(provider, tool)
        if rule is None:
            logger.warning(
                "policy: DENY (no rule) tool=%s thread=%s", qualified_name, thread_id
            )
            return False, "no policy rule for this tool (default deny)"
        if rule["scope"] == "deny":
            logger.warning(
                "policy: DENY (explicit) tool=%s thread=%s", qualified_name, thread_id
            )
            return False, "tool is explicitly denied"
        if rule["category"] not in ALLOWED_CATEGORIES:
            logger.warning(
                "policy: DENY (category %s) tool=%s thread=%s",
                rule["category"],
                qualified_name,
                thread_id,
            )
            return False, f"category '{rule['category']}' not allowed in this phase"

        # Phase 7: namespace scope for OCP tools
        if rule["scope"] == "namespace" and args is not None:
            ns = args.get("namespace")
            if ns and not _namespace_allowed(ns, rule):
                logger.warning(
                    "policy: DENY (namespace %s) tool=%s thread=%s",
                    ns,
                    qualified_name,
                    thread_id,
                )
                return False, f"namespace '{ns}' is outside WATCH_NAMESPACES"

        return True, "allowed"

    def filter_allowed(self, qualified_names: list[str]) -> list[str]:
        return [name for name in qualified_names if self.check(name)[0]]


def _namespace_allowed(namespace: str, rule: PolicyRule) -> bool:
    """Empty rule.namespaces means fall back to WATCH_NAMESPACES config."""
    allowed = rule["namespaces"] or app_config.WATCH_NAMESPACES
    if not allowed:
        return True  # unrestricted when WATCH_NAMESPACES unset
    return namespace in allowed

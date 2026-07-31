"""Traffic posture from NetworkPolicy structure (real OCP, not Sandbox name lists).

Classification rules (Kubernetes / OpenShift portable):
- Empty ``podSelector`` (no matchLabels) → namespace-wide (selects all pods in ns)
- Non-empty ``podSelector`` matching this app's pod labels → app-scoped
- Ingress/Egress mode uses NP union semantics for policies that select the app
"""

from __future__ import annotations

from typing import Any, Literal

from app.schemas.app_resources import (
    AccessState,
    NetworkPolicySummary,
    TrafficPosture,
)

PostureMode = Literal["open", "restricted", "isolated", "unknown"]


def _get(d: Any, *keys: str, default: Any = None) -> Any:
    if not isinstance(d, dict):
        return default
    for key in keys:
        val = d.get(key)
        if val is not None:
            return val
    return default


def _name(obj: dict) -> str:
    return (obj.get("metadata", {}) or {}).get("name", "") or ""


def _labels_match(selector: dict | None, pod_labels: dict) -> bool:
    if not selector:
        return True
    match_labels = _get(selector, "matchLabels", "match_labels", default={}) or {}
    if not match_labels:
        # Explicit empty podSelector = all pods in namespace
        return True
    for key, val in match_labels.items():
        if pod_labels.get(key) != val:
            return False
    return True


def _is_namespace_wide(pod_sel: dict | None) -> bool:
    """True when the policy selects every pod in the namespace."""
    if not pod_sel:
        return True
    match_labels = _get(pod_sel, "matchLabels", "match_labels", default={}) or {}
    match_exprs = _get(pod_sel, "matchExpressions", "match_expressions", default=[]) or []
    return not match_labels and not match_exprs


def _policy_types(spec: dict) -> set[str]:
    types = spec.get("policyTypes") or spec.get("policy_types") or []
    if types:
        return {str(t) for t in types}
    # Default K8s inference when policyTypes omitted
    out: set[str] = set()
    if "ingress" in spec:
        out.add("Ingress")
    if "egress" in spec:
        out.add("Egress")
    if not out:
        out.add("Ingress")
    return out


def _ingress_rules(spec: dict) -> list:
    return list(spec.get("ingress") or [])


def _egress_rules(spec: dict) -> list:
    return list(spec.get("egress") or [])


def _peer_hints(rules: list) -> list[str]:
    hints: list[str] = []
    seen: set[str] = set()

    def add(label: str) -> None:
        if label not in seen:
            seen.add(label)
            hints.append(label)

    for rule in rules:
        if not isinstance(rule, dict):
            continue
        peers = rule.get("from") or rule.get("to") or []
        if not peers:
            add("all sources/destinations")
            continue
        for peer in peers:
            if not isinstance(peer, dict):
                continue
            if _get(peer, "namespaceSelector", "namespace_selector") is not None:
                add("selected namespaces")
            if _get(peer, "podSelector", "pod_selector") is not None:
                add("selected pods")
            if _get(peer, "ipBlock", "ip_block") is not None:
                add("IP blocks")
    return hints


def _rule_hint(spec: dict, *, ingress: bool, egress: bool) -> str | None:
    parts: list[str] = []
    if ingress:
        rules = _ingress_rules(spec)
        if not rules and "Ingress" in _policy_types(spec):
            parts.append("ingress deny-all (no allow rules)")
        else:
            hints = _peer_hints(rules)
            if hints:
                parts.append("ingress allows " + ", ".join(hints[:3]))
    if egress:
        rules = _egress_rules(spec)
        if not rules and "Egress" in _policy_types(spec):
            parts.append("egress deny-all (no allow rules)")
        else:
            hints = _peer_hints(rules)
            if hints:
                parts.append("egress allows " + ", ".join(hints[:3]))
    return " · ".join(parts) if parts else None


def _summarize_policy(pol: dict, *, scope: Literal["namespace_wide", "app"]) -> NetworkPolicySummary:
    spec = pol.get("spec", {}) or {}
    types = _policy_types(spec)
    affects_ingress = "Ingress" in types
    affects_egress = "Egress" in types
    ing_rules = _ingress_rules(spec)
    eg_rules = _egress_rules(spec)
    isolating_ingress = affects_ingress and len(ing_rules) == 0
    isolating_egress = affects_egress and len(eg_rules) == 0
    return NetworkPolicySummary(
        name=_name(pol),
        scope=scope,
        affects_ingress=affects_ingress,
        affects_egress=affects_egress,
        isolating_ingress=isolating_ingress,
        isolating_egress=isolating_egress,
        rule_hint=_rule_hint(spec, ingress=affects_ingress, egress=affects_egress),
    )


def _mode_for(
    selecting: list[NetworkPolicySummary],
    *,
    direction: Literal["ingress", "egress"],
) -> PostureMode:
    relevant = [
        p
        for p in selecting
        if (p.affects_ingress if direction == "ingress" else p.affects_egress)
    ]
    if not relevant:
        return "open"
    has_allow = any(
        not (p.isolating_ingress if direction == "ingress" else p.isolating_egress)
        for p in relevant
    )
    if not has_allow:
        return "isolated"
    return "restricted"


def build_traffic_posture(
    read: tuple[AccessState, Any, str | None] | None,
    matched_pods: list[dict],
) -> TrafficPosture | None:
    """Build app traffic posture from NetworkPolicy objects (portable OCP semantics)."""
    if read is None:
        return TrafficPosture(state="unavailable", note="NetworkPolicy API not available")
    state, data, note = read
    if state != "ok":
        return TrafficPosture(state=state, note=note)

    pod_labels = [
        (p.get("metadata", {}) or {}).get("labels", {}) or {} for p in (matched_pods or [])
    ]
    if not pod_labels:
        return TrafficPosture(
            state="ok",
            ingress_mode="unknown",
            egress_mode="unknown",
            note="No pods to evaluate NetworkPolicy selectors against",
        )

    ns_wide: list[NetworkPolicySummary] = []
    app_scoped: list[NetworkPolicySummary] = []

    for pol in data or []:
        if not isinstance(pol, dict):
            continue
        spec = pol.get("spec", {}) or {}
        pod_sel = _get(spec, "podSelector", "pod_selector", default={}) or {}
        if not any(_labels_match(pod_sel, labels) for labels in pod_labels):
            continue
        if _is_namespace_wide(pod_sel):
            ns_wide.append(_summarize_policy(pol, scope="namespace_wide"))
        else:
            app_scoped.append(_summarize_policy(pol, scope="app"))

    ns_wide.sort(key=lambda p: p.name)
    app_scoped.sort(key=lambda p: p.name)
    selecting = ns_wide + app_scoped

    ingress_mode = _mode_for(selecting, direction="ingress")
    egress_mode = _mode_for(selecting, direction="egress")
    isolating = ingress_mode == "isolated" or any(p.isolating_ingress for p in app_scoped)

    ns_summary = None
    if ns_wide:
        ing = sum(1 for p in ns_wide if p.affects_ingress)
        eg = sum(1 for p in ns_wide if p.affects_egress)
        peer_bits: list[str] = []
        for p in ns_wide:
            if p.rule_hint and "allows" in (p.rule_hint or ""):
                # collect unique allow phrases lightly
                for part in (p.rule_hint or "").split(" · "):
                    if part.startswith("ingress allows"):
                        peer_bits.append(part.replace("ingress allows ", ""))
        peer_txt = ""
        if peer_bits:
            uniq = []
            for b in peer_bits:
                for piece in b.split(", "):
                    if piece not in uniq:
                        uniq.append(piece)
            peer_txt = f" · peers: {', '.join(uniq[:4])}"
        ns_summary = (
            f"{len(ns_wide)} namespace-wide policy(ies) select all pods "
            f"(Ingress×{ing}, Egress×{eg}){peer_txt}"
        )

    warning = None
    if isolating or ingress_mode == "isolated":
        warning = (
            "Ingress is isolated or deny-all for this app’s pods — "
            "clients (Routes/Services) may be blocked unless another policy allows them"
        )
    elif app_scoped and ingress_mode == "restricted":
        isolating_apps = [p.name for p in app_scoped if p.isolating_ingress]
        if isolating_apps:
            warning = (
                f"App NetworkPolicy ({', '.join(isolating_apps)}) has no ingress allow rules — "
                "may deny traffic that namespace-wide policies would otherwise permit"
            )

    return TrafficPosture(
        state="ok",
        ingress_mode=ingress_mode,
        egress_mode=egress_mode,
        namespace_wide_count=len(ns_wide),
        namespace_wide_summary=ns_summary,
        app_policies=app_scoped,
        isolating=bool(isolating),
        warning=warning,
    )

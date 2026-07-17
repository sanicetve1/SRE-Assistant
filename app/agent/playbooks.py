"""Phase 9 — rules-first investigation playbooks.

Symptom facts from OCPFactExtractor drive deterministic next-step suggestions.
Append new Tier 1/2 entries to PLAYBOOKS; no graph or API changes required.
"""

from dataclasses import dataclass

from app.agent.state import Fact

_HIGH_SEVERITIES = frozenset({"high", "medium"})
_FAILING_PHASES = frozenset({"Failed", "Pending", "Unknown"})


@dataclass(frozen=True)
class PlaybookEntry:
    id: str
    match_symptom: str | None
    match_phase: str | None
    match_composite: str | None
    severity: str
    next_tools: tuple[str, ...]
    explanation: str
    step_templates: tuple[str, ...]


PLAYBOOKS: tuple[PlaybookEntry, ...] = (
    PlaybookEntry(
        id="crash_loop_backoff",
        match_symptom="CrashLoopBackOff",
        match_phase=None,
        match_composite=None,
        severity="high",
        next_tools=("pods_log", "events_list", "pods_get"),
        explanation="Container is crash-looping; agent gathers logs/events first.",
        # Operator-only (writes) — read tools are next_tools for the agent
        step_templates=(
            "Fix the application or config causing the crash (code, env, probes) — agent is read-only.",
            "After the fix, delete the pod to force a restart: oc delete pod <failing-pod> -n <namespace>",
        ),
    ),
    PlaybookEntry(
        id="image_pull_backoff",
        match_symptom="ImagePullBackOff",
        match_phase=None,
        match_composite=None,
        severity="high",
        next_tools=("pods_get", "events_list"),
        explanation="Image pull is failing; agent inspects pod/events first.",
        step_templates=(
            "Correct the image name/tag or add a pull secret to the ServiceAccount (write).",
            "Confirm the image exists in the registry your cluster can reach.",
        ),
    ),
    PlaybookEntry(
        id="container_config_error",
        match_symptom="CreateContainerConfigError",
        match_phase=None,
        match_composite=None,
        severity="high",
        next_tools=("pods_get", "events_list", "resources_list"),
        explanation=(
            "Container cannot start due to bad config "
            "(missing ConfigMap/Secret key, volume, or env reference)."
        ),
        step_templates=(
            "Add the missing ConfigMap/Secret key (or fix the env/volume reference) on this app — write access required.",
            "Recreate pods after the fix: oc delete pod -n <namespace> -l app=<app>",
        ),
    ),
    PlaybookEntry(
        id="build_pod_completed",
        match_symptom=None,
        match_phase="Completed",
        match_composite="build_pod",
        severity="info",
        next_tools=("pods_list",),
        explanation="Completed build pods are normal; agent re-checks workload pods.",
        step_templates=(),
    ),
    PlaybookEntry(
        id="app_unreachable_all_running",
        match_symptom=None,
        match_phase=None,
        match_composite="all_running",
        severity="medium",
        next_tools=("resources_list", "pods_log"),
        explanation="Pods are Running but the app may be unreachable; agent checks Route/Service.",
        step_templates=(
            "Verify the route from your browser or curl (out-of-band network check).",
            "If selectors/ports are wrong, edit the Service/Route (write) to match the pods.",
        ),
    ),
    PlaybookEntry(
        id="no_pods_in_namespace",
        match_symptom=None,
        match_phase=None,
        match_composite="no_pods",
        severity="medium",
        next_tools=("events_list", "resources_list"),
        explanation=(
            "No pods found; agent checks Deployment/StatefulSet/events before concluding."
        ),
        step_templates=(
            "If the workload replicas are 0, scale the real kind "
            "(deploy|sts|dc), e.g. oc scale sts/<app> -n <namespace> --replicas=2 "
            "— never scale deploy/ when the workload is a StatefulSet.",
            "If desired replicas are already > 0 but no pods exist, do not scale; "
            "inspect the workload events/spec and fix blockers, or redeploy manifests.",
            "If the workload was deleted, redeploy the application manifests.",
        ),
    ),
    PlaybookEntry(
        id="healthy_no_failure",
        match_symptom=None,
        match_phase=None,
        match_composite="healthy",
        severity="info",
        next_tools=("resources_list",),
        explanation="No failing pods detected; agent may verify routes.",
        step_templates=(),
    ),
)

_BY_SYMPTOM: dict[str, PlaybookEntry] = {
    p.match_symptom: p for p in PLAYBOOKS if p.match_symptom
}
# Alias common kube waiting reasons onto the ImagePull playbook
if "ImagePullBackOff" in _BY_SYMPTOM:
    _BY_SYMPTOM["ErrImagePull"] = _BY_SYMPTOM["ImagePullBackOff"]


def _pod_facts(facts: list[Fact]) -> list[Fact]:
    return [f for f in facts if f["subject_type"] == "pod"]


def _symptoms(facts: list[Fact]) -> set[str]:
    return {f["value"] for f in facts if f["key"] == "symptom"}


def _severities(facts: list[Fact]) -> set[str]:
    return {f["value"] for f in facts if f["key"] == "severity"}


def _phases_by_subject(facts: list[Fact]) -> dict[str, str]:
    phases: dict[str, str] = {}
    for f in facts:
        if f["key"] == "phase":
            phases[f["subject"]] = f["value"]
    return phases


def _has_build_completed(phases: dict[str, str]) -> bool:
    for subject, phase in phases.items():
        if phase == "Completed" and _is_build_pod_subject(subject):
            return True
    return False


def _is_build_pod_subject(subject: str) -> bool:
    name = subject.split("/", 1)[-1]
    return "build" in name.lower()


def _all_running(phases: dict[str, str]) -> bool:
    if not phases:
        return False
    return all(phase == "Running" for phase in phases.values())


def _has_failing_phase(phases: dict[str, str]) -> bool:
    return any(phase in _FAILING_PHASES for phase in phases.values())


def _pod_counts(facts: list[Fact]) -> list[str]:
    return [f["value"] for f in facts if f["key"] == "pod_count"]


def match_playbooks(facts: list[Fact]) -> list[PlaybookEntry]:
    """Return playbook entries matching session facts, highest priority first."""
    if not facts:
        return []

    matched: list[PlaybookEntry] = []
    seen: set[str] = set()

    def add(entry: PlaybookEntry) -> None:
        if entry.id not in seen:
            seen.add(entry.id)
            matched.append(entry)

    for symptom in sorted(_symptoms(facts)):
        entry = _BY_SYMPTOM.get(symptom)
        if entry:
            add(entry)

    if "0" in _pod_counts(facts) and not _symptoms(facts):
        no_pods = next(p for p in PLAYBOOKS if p.id == "no_pods_in_namespace")
        add(no_pods)
        return matched

    phases = _phases_by_subject(_pod_facts(facts))
    if _has_build_completed(phases):
        build_entry = next(p for p in PLAYBOOKS if p.id == "build_pod_completed")
        add(build_entry)

    symptoms = _symptoms(facts)
    severities = _severities(facts)
    has_high = bool(symptoms) or bool(severities & _HIGH_SEVERITIES)
    has_failing_phase = _has_failing_phase(phases)

    if phases and not has_high and not has_failing_phase:
        if _all_running(phases) and not _has_build_completed(phases):
            app_entry = next(
                p for p in PLAYBOOKS if p.id == "app_unreachable_all_running"
            )
            add(app_entry)
        healthy_entry = next(p for p in PLAYBOOKS if p.id == "healthy_no_failure")
        add(healthy_entry)

    return matched


def format_playbook_steps(entries: list[PlaybookEntry]) -> str:
    """Render matched playbooks + operator-only actions (no agent read-tool homework)."""
    if not entries:
        return ""

    lines: list[str] = []
    step_num = 1
    for entry in entries:
        lines.append(f"{step_num}. Playbook ({entry.id}): {entry.explanation}")
        step_num += 1
        for template in entry.step_templates:
            lines.append(f"{step_num}. {template}")
            step_num += 1
    return "\n".join(lines)

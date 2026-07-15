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
        explanation="Container is crash-looping; inspect logs and recent events.",
        step_templates=(
            "Fetch pod logs with pods_log (or oc logs) for the failing container.",
            "List namespace events with events_list to see BackOff or probe failures.",
            "Describe the pod with pods_get for restart count and last state.",
        ),
    ),
    PlaybookEntry(
        id="image_pull_backoff",
        match_symptom="ImagePullBackOff",
        match_phase=None,
        match_composite=None,
        severity="high",
        next_tools=("pods_get", "events_list"),
        explanation="Image pull is failing; verify image name, tag, and pull secrets.",
        step_templates=(
            "Get pod details with pods_get and check container image references.",
            "Run oc describe pod on the failing pod for ImagePullBackOff events.",
            "Confirm the image exists in the registry and pull secrets are mounted.",
        ),
    ),
    PlaybookEntry(
        id="build_pod_completed",
        match_symptom=None,
        match_phase="Completed",
        match_composite="build_pod",
        severity="info",
        next_tools=("pods_list",),
        explanation="Completed build pods are normal; check the Deployment workload pod.",
        step_templates=(
            "Treat Completed *-build pods as finished build jobs, not app failures.",
            "List pods again and focus on the Deployment replica (Running phase).",
            "If the app pod is not Running, investigate that pod instead of the build pod.",
        ),
    ),
    PlaybookEntry(
        id="app_unreachable_all_running",
        match_symptom=None,
        match_phase=None,
        match_composite="all_running",
        severity="medium",
        next_tools=("resources_list",),
        explanation="Pods are Running but the app may be unreachable; check routes and services.",
        step_templates=(
            "List Route and Service resources with resources_list in the namespace.",
            "Verify the route host resolves and the service selects the correct pod labels.",
            "Tail application logs on the Running workload pod if routing looks correct.",
        ),
    ),
    PlaybookEntry(
        id="no_pods_in_namespace",
        match_symptom=None,
        match_phase=None,
        match_composite="no_pods",
        severity="medium",
        next_tools=("events_list", "resources_list"),
        explanation="Namespace has no pods; workload may be scaled down or not yet deployed.",
        step_templates=(
            "List recent events with events_list for ScalingReplicaSet or pod delete activity.",
            "Check Deployments and ReplicaSets with resources_list in the namespace.",
            "Scale the workload back up or redeploy if the application was stopped.",
        ),
    ),
    PlaybookEntry(
        id="healthy_no_failure",
        match_symptom=None,
        match_phase=None,
        match_composite="healthy",
        severity="info",
        next_tools=("resources_list", "pods_log"),
        explanation="No failing pods detected; optional route and log checks for verification.",
        step_templates=(
            "Confirm routes and services with resources_list if user reports app issues.",
            "Optionally tail logs on the main workload pod to verify application health.",
            "Re-ask with a specific pod name if deeper investigation is needed.",
        ),
    ),
)

_BY_SYMPTOM: dict[str, PlaybookEntry] = {
    p.match_symptom: p for p in PLAYBOOKS if p.match_symptom
}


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
    """Render matched playbooks as numbered playbook bullets."""
    if not entries:
        return ""

    lines: list[str] = []
    step_num = 1
    for entry in entries:
        lines.append(f"{step_num}. Playbook ({entry.id}): {entry.explanation}")
        step_num += 1
        if entry.next_tools:
            tools = ", ".join(entry.next_tools)
            lines.append(f"{step_num}. Suggested tools: {tools}")
            step_num += 1
        for template in entry.step_templates:
            lines.append(f"{step_num}. {template}")
            step_num += 1
    return "\n".join(lines)

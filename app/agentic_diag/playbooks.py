"""Deterministic remediation playbooks keyed by engine root_cause (RP1/RP5)."""

from __future__ import annotations

from typing import Any, Callable

from app.schemas.agentic_diag import RemediationPlan, RemediationStep

PlaybookFn = Callable[..., list[RemediationStep]]


def build_remediation_plan(evidence: dict[str, Any]) -> RemediationPlan:
    """Build an ordered troubleshooting plan from evidence pack + cause."""
    diagnosis = evidence.get("diagnosis") or {}
    app = evidence.get("app") or {}
    name = str(app.get("name") or "app")
    namespace = str(app.get("namespace") or "default")
    root = str(diagnosis.get("root_cause") or "unknown")
    conf = float(diagnosis.get("confidence") or 0.0)
    summary = str(diagnosis.get("summary") or "")

    builder = _PLAYBOOKS.get(root, _playbook_generic)
    steps = builder(name=name, namespace=namespace, evidence=evidence)
    steps = _enrich_results(steps, evidence)

    if not summary:
        summary = _default_summary(root, name, namespace)

    return RemediationPlan(
        root_cause=root,
        summary=summary,
        confidence=conf,
        steps=steps,
    )


def first_mutate_step(plan: RemediationPlan) -> RemediationStep | None:
    for step in plan.steps:
        if step.requires_approval and step.kind == "mutate" and step.command:
            return step
    return None


def covered_root_causes() -> frozenset[str]:
    return frozenset(_PLAYBOOKS.keys())


# --- helpers -----------------------------------------------------------------


def _s(
    id_: str,
    *,
    kind: str,
    title: str,
    why: str,
    command: str | None,
    expected: str,
    requires_approval: bool = False,
) -> RemediationStep:
    return RemediationStep(
        id=id_,
        kind=kind,  # type: ignore[arg-type]
        title=title,
        why=why,
        command=command,
        expected=expected,
        requires_approval=requires_approval,
    )


def _desired_replicas(evidence: dict) -> int:
    enrichment = evidence.get("enrichment") or {}
    rollout = enrichment.get("rollout") or {}
    for key in ("desired", "replicas"):
        try:
            val = int(rollout.get(key))
            if val >= 0:
                return max(val, 1) if val == 0 else val
        except (TypeError, ValueError):
            pass
    diagnosis = evidence.get("diagnosis") or {}
    for act in diagnosis.get("operator_actions") or []:
        cmd = str(act.get("command") or "")
        if "--replicas=" in cmd:
            try:
                return int(cmd.split("--replicas=", 1)[1].split()[0])
            except (IndexError, ValueError):
                pass
    return 1


# --- Tier-1 playbooks --------------------------------------------------------


def _playbook_crash_loop(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Confirm last termination reason and exit code",
            why="Distinguish OOMKilled (137) vs Error vs config failure",
            command=(
                f"oc get pod -n {namespace} -l app={name} "
                f"-o jsonpath=\"{{range .items[*].status.containerStatuses[*]}}"
                f"{{.name}} {{.lastState.terminated.reason}} "
                f"exit={{.lastState.terminated.exitCode}}{{\"\\n\"}}{{end}}\""
            ),
            expected="OOMKilled exit=137 OR Error exit=1 OR CreateContainerConfigError",
        ),
        _s(
            "2",
            kind="read",
            title="Inspect recent container logs",
            why="Find stack trace, missing key, or fatal startup error",
            command=f"oc logs -n {namespace} -l app={name} --tail=100 --previous",
            expected="Clear error line / traceback / missing config message",
        ),
        _s(
            "3",
            kind="read",
            title="Verify image and pull status",
            why="Rule out bad tag / pull issues that look like crashes",
            command=f"oc describe pod -n {namespace} -l app={name}",
            expected="Image resolves; no ImagePullBackOff",
        ),
        _s(
            "4",
            kind="verify",
            title="Check ConfigMap / Secret mounts and keys",
            why="CrashLoop often comes from missing keys or bad mounts",
            command=f"oc describe deploy/{name} -n {namespace}",
            expected="All volume mounts and envFrom references exist",
        ),
        _s(
            "5",
            kind="verify",
            title="Check memory limits if OOM is suspected",
            why="If exit 137 / OOMKilled, recreate alone will not fix it",
            command=f"oc get deploy/{name} -n {namespace} -o yaml",
            expected="limits.memory adequate; increase if OOMKilled",
        ),
        _s(
            "6",
            kind="mutate",
            title="Recreate pod after fix",
            why="Pick up corrected config/image/limits",
            command=f"oc delete pod -n {namespace} -l app={name}",
            expected="New pod starts and reaches Ready",
            requires_approval=True,
        ),
        _s(
            "7",
            kind="verify",
            title="Confirm recovery",
            why="Ensure endpoints/Ready recovered after recreate",
            command=f"oc get pods,endpoints -n {namespace} -l app={name}",
            expected="Pod Ready 1/1 and endpoints populated",
        ),
        _s(
            "8",
            kind="advisory",
            title="If still failing — rollback or escalate",
            why="Recreate did not address root cause",
            command=f"oc rollout undo deploy/{name} -n {namespace}",
            expected="Prior revision healthy, or escalate with logs+events pack",
        ),
    ]


def _playbook_oom_killed(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Confirm OOMKilled / exit 137",
            why="Prove memory kill vs other crash reasons",
            command=(
                f"oc get pod -n {namespace} -l app={name} "
                f"-o jsonpath=\"{{range .items[*].status.containerStatuses[*]}}"
                f"{{.name}} {{.lastState.terminated.reason}} "
                f"exit={{.lastState.terminated.exitCode}}{{\"\\n\"}}{{end}}\""
            ),
            expected="reason=OOMKilled exit=137",
        ),
        _s(
            "2",
            kind="read",
            title="Inspect current memory requests/limits",
            why="Recreate without raising limits will OOM again",
            command=(
                f"oc get deploy/{name} -n {namespace} "
                f"-o jsonpath={{.spec.template.spec.containers[*].resources}}"
            ),
            expected="limits.memory present; compare to actual usage",
        ),
        _s(
            "3",
            kind="read",
            title="Check namespace Quota / LimitRange headroom",
            why="Quota may block a higher memory limit",
            command=f"oc get resourcequota,limitrange -n {namespace}",
            expected="Enough quota headroom to raise limits",
        ),
        _s(
            "4",
            kind="advisory",
            title="Raise memory limit (and request) on the workload",
            why="Stop the OOM cycle",
            command=(
                f"oc set resources deploy/{name} -n {namespace} "
                f"--limits=memory=512Mi --requests=memory=256Mi"
            ),
            expected="New revision rolls out with higher limits",
        ),
        _s(
            "5",
            kind="mutate",
            title="Recreate pod to pick up new limits",
            why="Force a fresh container with updated resources",
            command=f"oc delete pod -n {namespace} -l app={name}",
            expected="Pod stays Running without OOMKilled",
            requires_approval=True,
        ),
        _s(
            "6",
            kind="verify",
            title="Confirm no new OOM events",
            why="Validate the memory change worked",
            command=f"oc get pods,events -n {namespace} -l app={name}",
            expected="Ready 1/1; no fresh OOMKilled events",
        ),
    ]


def _playbook_image_pull(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Confirm image reference on the workload",
            why="Catch typo'd tags or wrong registry path",
            command=(
                f"oc get deploy/{name} -n {namespace} "
                f"-o jsonpath={{.spec.template.spec.containers[*].image}}"
            ),
            expected="Image name/tag looks correct for your registry",
        ),
        _s(
            "2",
            kind="read",
            title="Inspect ImagePullBackOff / ErrImagePull events",
            why="See whether failure is auth, not-found, or network",
            command=f"oc describe pod -n {namespace} -l app={name}",
            expected="Event message explains pull failure (manifest unknown / unauthorized)",
        ),
        _s(
            "3",
            kind="verify",
            title="Check imagePullSecrets on the service account / pod",
            why="Private registries need a valid pull secret",
            command=f"oc get pod -n {namespace} -l app={name} -o yaml",
            expected="imagePullSecrets present and Secret exists in namespace",
        ),
        _s(
            "4",
            kind="verify",
            title="Validate pull secret exists",
            why="Missing or wrong-type secret blocks pulls",
            command=f"oc get secrets -n {namespace}",
            expected="dockerconfigjson secret referenced by the pod exists",
        ),
        _s(
            "5",
            kind="advisory",
            title="Fix image tag or pull secret, then recreate",
            why="Pull will keep failing until image/auth is corrected",
            command=f"oc set image deploy/{name} *=<corrected-image> -n {namespace}",
            expected="New rollout uses a pullable image",
        ),
        _s(
            "6",
            kind="mutate",
            title="Recreate pod to retry pull",
            why="Force a fresh pull after image/secret fix",
            command=f"oc delete pod -n {namespace} -l app={name}",
            expected="Pod pulls successfully and becomes Ready",
            requires_approval=True,
        ),
        _s(
            "7",
            kind="verify",
            title="Confirm image is running",
            why="Verify pull succeeded end-to-end",
            command=f"oc get pods -n {namespace} -l app={name} -o wide",
            expected="STATUS Running / Ready 1/1",
        ),
    ]


def _playbook_image_pull_secret_missing(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Confirm image and pull-secret references",
            why="Private image needs a dockerconfigjson secret",
            command=f"oc get deploy/{name} -n {namespace} -o yaml",
            expected="image + imagePullSecrets / SA pull secrets identified",
        ),
        _s(
            "2",
            kind="verify",
            title="List secrets in the namespace",
            why="Confirm the referenced pull secret exists",
            command=f"oc get secrets -n {namespace}",
            expected="dockerconfigjson secret present",
        ),
        _s(
            "3",
            kind="advisory",
            title="Create or link the pull secret",
            why="Auth must succeed before the image can pull",
            command=(
                f"oc create secret docker-registry <pull-secret> -n {namespace} "
                f"--docker-server=<registry> --docker-username=<user> "
                f"--docker-password=<token> && "
                f"oc secrets link default <pull-secret> --for=pull -n {namespace}"
            ),
            expected="SA / pod references a working pull secret",
        ),
        _s(
            "4",
            kind="mutate",
            title="Recreate pod to retry authenticated pull",
            why="Pick up new pull secret binding",
            command=f"oc delete pod -n {namespace} -l app={name}",
            expected="Image pulls; pod becomes Ready",
            requires_approval=True,
        ),
        _s(
            "5",
            kind="verify",
            title="Confirm pods running",
            why="End-to-end pull success",
            command=f"oc get pods -n {namespace} -l app={name}",
            expected="Running / Ready 1/1",
        ),
    ]


def _playbook_selector_mismatch(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    # Service-only fix is the common case — no delete-pod Approve gate.
    return [
        _s(
            "1",
            kind="read",
            title="Inspect Service selector",
            why="Confirm which labels the Service requires",
            command=(
                f"oc get svc/{name} -n {namespace} "
                f"-o jsonpath={{.spec.selector}}"
            ),
            expected="spec.selector keys/values identified",
        ),
        _s(
            "2",
            kind="read",
            title="Inspect Pod / workload template labels",
            why="Find the label mismatch against the Service selector",
            command=(
                f"oc get deploy/{name} -n {namespace} "
                f"-o jsonpath={{.spec.template.metadata.labels}}"
            ),
            expected="template.metadata.labels compared to Service selector",
        ),
        _s(
            "3",
            kind="verify",
            title="List pods by workload app label",
            why="Prove pods exist but may not match the Service selector",
            command=f"oc get pods -n {namespace} -l app={name} --show-labels",
            expected="Pods Running with labels that differ from Service selector",
        ),
        _s(
            "4",
            kind="verify",
            title="Confirm Endpoints empty before fix",
            why="Empty endpoints prove no backends are selected",
            command=f"oc get endpoints {name} -n {namespace} -o wide",
            expected="No ready addresses",
        ),
        _s(
            "5",
            kind="advisory",
            title="Align Service selector to pod labels",
            why="Endpoints stay empty until labels match — prefer patching Service",
            command=(
                f"oc patch svc/{name} -n {namespace} --type merge "
                f"-p '{{\"spec\":{{\"selector\":{{\"app\":\"{name}\"}}}}}}'"
            ),
            expected="Service selector matches workload pod labels",
        ),
        _s(
            "6",
            kind="verify",
            title="Confirm Endpoints populated",
            why="Traffic path recovers only when ready addresses appear",
            command=f"oc get endpoints {name} -n {namespace} -o wide",
            expected="Ready addresses listed for the Service",
        ),
        _s(
            "7",
            kind="advisory",
            title="Only if you changed pod labels instead — rollout restart",
            why="Service-only patch does not need pod delete",
            command=f"oc rollout restart deploy/{name} -n {namespace}",
            expected="New pods carry corrected labels (if template was patched)",
        ),
    ]


def _playbook_scaled_to_zero(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    replicas = _desired_replicas(evidence)
    return [
        _s(
            "1",
            kind="read",
            title="Confirm desired replicas are zero",
            why="Prove scale-down vs crash / pending",
            command=(
                f"oc get deploy/{name} -n {namespace} "
                f"-o jsonpath={{.spec.replicas}}{{\" \"}}{{.status.readyReplicas}}"
            ),
            expected="spec.replicas=0 (ready may be empty/0)",
        ),
        _s(
            "2",
            kind="read",
            title="Check recent scale / rollout events",
            why="See whether scale-down was intentional",
            command=f"oc get events -n {namespace} --field-selector involvedObject.name={name}",
            expected="ScalingReplicaSet or explicit scale event",
        ),
        _s(
            "3",
            kind="mutate",
            title=f"Scale workload back to {replicas}",
            why="Restore capacity so pods/endpoints can return",
            command=f"oc scale deploy/{name} -n {namespace} --replicas={replicas}",
            expected=f"spec.replicas={replicas}",
            requires_approval=True,
        ),
        _s(
            "4",
            kind="verify",
            title="Confirm pods and endpoints recover",
            why="Traffic path needs Ready pods behind the Service",
            command=f"oc get pods,endpoints -n {namespace} -l app={name}",
            expected="Pod Ready and endpoints populated",
        ),
    ]


def _playbook_no_pods(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    replicas = _desired_replicas(evidence)
    return [
        _s(
            "1",
            kind="read",
            title="Check workload desired vs ready replicas",
            why="Distinguish scaled-to-zero vs failed create vs wrong selector",
            command=f"oc get deploy/{name} -n {namespace} -o wide",
            expected="Desired > 0 but 0 pods, OR desired=0",
        ),
        _s(
            "2",
            kind="read",
            title="Inspect ReplicaSet / pod create events",
            why="Quota, admission, or image errors often block pod create",
            command=f"oc describe deploy/{name} -n {namespace}",
            expected="Events explain why pods are missing",
        ),
        _s(
            "3",
            kind="verify",
            title="Check ResourceQuota / LimitRange",
            why="Quota exceeded looks like 'no pods'",
            command=f"oc get resourcequota,limitrange -n {namespace}",
            expected="Headroom available or quota identified as blocker",
        ),
        _s(
            "4",
            kind="mutate",
            title=f"Scale to {replicas} if desired is 0",
            why="Only when replicas were intentionally or accidentally zero",
            command=f"oc scale deploy/{name} -n {namespace} --replicas={replicas}",
            expected="Pods created",
            requires_approval=True,
        ),
        _s(
            "5",
            kind="verify",
            title="Confirm pods appear",
            why="End-to-end recovery check",
            command=f"oc get pods -n {namespace} -l app={name}",
            expected="At least one pod Pending/Running",
        ),
    ]


def _playbook_readiness_failing(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Confirm pod Ready condition and probe config",
            why="Readiness failing keeps endpoints empty while container runs",
            command=f"oc describe pod -n {namespace} -l app={name}",
            expected="Readiness probe failing; note path/port/delay",
        ),
        _s(
            "2",
            kind="read",
            title="Inspect application logs",
            why="App may not be listening on the probe port yet",
            command=f"oc logs -n {namespace} -l app={name} --tail=100",
            expected="Listen address / startup error / dependency failure",
        ),
        _s(
            "3",
            kind="verify",
            title="Compare Service targetPort to containerPort / probe",
            why="Wrong port is a common readiness + traffic failure",
            command=(
                f"oc get svc/{name} deploy/{name} -n {namespace} -o yaml"
            ),
            expected="targetPort matches container listen port and probe",
        ),
        _s(
            "4",
            kind="advisory",
            title="Fix probe path/port or app listen address",
            why="Endpoints only include Ready pods",
            command=f"oc edit deploy/{name} -n {namespace}",
            expected="Readiness probe succeeds; pod Ready 1/1",
        ),
        _s(
            "5",
            kind="mutate",
            title="Recreate pod after probe/app fix",
            why="Pick up corrected probe or config",
            command=f"oc delete pod -n {namespace} -l app={name}",
            expected="New pod becomes Ready",
            requires_approval=True,
        ),
        _s(
            "6",
            kind="verify",
            title="Confirm Ready and endpoints",
            why="Traffic recovers when Ready addresses appear",
            command=f"oc get pods,endpoints -n {namespace} -l app={name}",
            expected="Ready 1/1 and endpoints populated",
        ),
    ]


def _playbook_port_mismatch(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Inspect Service ports / targetPort",
            why="Traffic fails when targetPort ≠ containerPort",
            command=f"oc get svc/{name} -n {namespace} -o yaml",
            expected="port and targetPort identified",
        ),
        _s(
            "2",
            kind="read",
            title="Inspect container ports on the workload",
            why="Find the port the process actually listens on",
            command=(
                f"oc get deploy/{name} -n {namespace} "
                f"-o jsonpath={{.spec.template.spec.containers[*].ports}}"
            ),
            expected="containerPort values listed",
        ),
        _s(
            "3",
            kind="advisory",
            title="Align Service targetPort to containerPort",
            why="Endpoints may exist but traffic still 503/connection refused",
            command=(
                f"oc patch svc/{name} -n {namespace} --type merge "
                f"-p '{{\"spec\":{{\"ports\":[{{\"port\":8080,\"targetPort\":8080}}]}}}}'"
            ),
            expected="targetPort matches container listen port",
        ),
        _s(
            "4",
            kind="verify",
            title="Confirm endpoints and a probe succeed",
            why="Validate the traffic path after the port fix",
            command=f"oc get endpoints {name} -n {namespace} -o wide",
            expected="Ready addresses; HTTP probe succeeds on next scan",
        ),
    ]


def _playbook_route_not_admitted(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Inspect Route admission status",
            why="Router must Admit the route before external traffic works",
            command=f"oc get route/{name} -n {namespace} -o yaml",
            expected="status.ingress[].conditions Admitt=True or reason listed",
        ),
        _s(
            "2",
            kind="read",
            title="Check Route host / TLS / to.service",
            why="Host collision, bad TLS, or wrong service name blocks admission",
            command=f"oc describe route/{name} -n {namespace}",
            expected="Clear admission message (HostAlreadyClaimed, etc.)",
        ),
        _s(
            "3",
            kind="verify",
            title="Confirm backing Service exists",
            why="Route cannot admit if Service is missing",
            command=f"oc get svc/{name} -n {namespace}",
            expected="Service found",
        ),
        _s(
            "4",
            kind="advisory",
            title="Fix host / TLS / service reference on the Route",
            why="Admission is controlled by the ingress router",
            command=f"oc edit route/{name} -n {namespace}",
            expected="Admitted=True on status.ingress",
        ),
        _s(
            "5",
            kind="verify",
            title="Re-check Route and HTTP reachability",
            why="External path recovers after admission",
            command=f"oc get route/{name} -n {namespace}",
            expected="Admitted; host resolves",
        ),
    ]


def _playbook_route_missing(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="List Routes in the namespace",
            why="Confirm whether the Route is missing or misnamed",
            command=f"oc get routes -n {namespace}",
            expected="No route for this app, or wrong name",
        ),
        _s(
            "2",
            kind="verify",
            title="Confirm Service exists to expose",
            why="Route needs a Service backend",
            command=f"oc get svc/{name} -n {namespace}",
            expected="Service present",
        ),
        _s(
            "3",
            kind="advisory",
            title="Create or restore the Route",
            why="External traffic requires a Route (or Ingress)",
            command=f"oc expose svc/{name} -n {namespace}",
            expected="Route created and admitted",
        ),
        _s(
            "4",
            kind="verify",
            title="Confirm Route host",
            why="Validate the external path exists",
            command=f"oc get route -n {namespace} -l app={name}",
            expected="Host assigned; Admitted=True",
        ),
    ]


def _playbook_route_tls_misconfigured(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Inspect Route TLS termination",
            why="Bad cert / termination type breaks HTTPS clients",
            command=f"oc get route/{name} -n {namespace} -o yaml",
            expected="tls.termination and certificate fields reviewed",
        ),
        _s(
            "2",
            kind="read",
            title="Describe Route for TLS errors",
            why="Router surfaces TLS problems in events/status",
            command=f"oc describe route/{name} -n {namespace}",
            expected="TLS-related message identified",
        ),
        _s(
            "3",
            kind="advisory",
            title="Fix termination type or certificate secret",
            why="Edge/reencrypt/passthrough must match the backend",
            command=f"oc edit route/{name} -n {namespace}",
            expected="HTTPS handshake succeeds",
        ),
        _s(
            "4",
            kind="verify",
            title="Re-check Route and probe HTTPS",
            why="Confirm external TLS path",
            command=f"oc get route/{name} -n {namespace}",
            expected="Admitted; TLS configured as intended",
        ),
    ]


def _playbook_config_key_missing(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Confirm CreateContainerConfigError / missing key",
            why="Missing ConfigMap/Secret keys block container start",
            command=f"oc describe pod -n {namespace} -l app={name}",
            expected="couldn't find key / CreateContainerConfigError",
        ),
        _s(
            "2",
            kind="verify",
            title="Inspect envFrom / volume mounts on the deploy",
            why="Find which ConfigMap/Secret key is referenced",
            command=f"oc get deploy/{name} -n {namespace} -o yaml",
            expected="Referenced keys listed",
        ),
        _s(
            "3",
            kind="verify",
            title="Check ConfigMap and Secret keys exist",
            why="Key must exist before the pod can start",
            command=f"oc get configmap,secret -n {namespace}",
            expected="Named objects exist with required keys",
        ),
        _s(
            "4",
            kind="advisory",
            title="Add the missing key or fix the reference",
            why="Container will not start until the key resolves",
            command=f"oc edit configmap <name> -n {namespace}",
            expected="Key present; reference matches",
        ),
        _s(
            "5",
            kind="mutate",
            title="Recreate pod after config fix",
            why="Pick up corrected ConfigMap/Secret",
            command=f"oc delete pod -n {namespace} -l app={name}",
            expected="Pod Running / Ready",
            requires_approval=True,
        ),
        _s(
            "6",
            kind="verify",
            title="Confirm containers started",
            why="Config error cleared",
            command=f"oc get pods -n {namespace} -l app={name}",
            expected="Running; no CreateContainerConfigError",
        ),
    ]


def _playbook_secret_key_missing(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    # Same shape as config_key_missing but Secret-focused.
    steps = _playbook_config_key_missing(name=name, namespace=namespace, evidence=evidence)
    out = []
    for step in steps:
        data = step.model_dump()
        data["title"] = data["title"].replace("ConfigMap and Secret", "Secret")
        if "configmap" in (data.get("command") or ""):
            data["command"] = f"oc edit secret <name> -n {namespace}"
        out.append(RemediationStep.model_validate(data))
    return out


def _playbook_volume_mount_failed(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Inspect volume mount / attach errors",
            why="Failed mounts leave pods Pending or CrashLoop",
            command=f"oc describe pod -n {namespace} -l app={name}",
            expected="FailedMount / FailedAttachVolume message",
        ),
        _s(
            "2",
            kind="verify",
            title="Check PVC status",
            why="Pending PVC blocks mounts",
            command=f"oc get pvc -n {namespace}",
            expected="Bound PVC or Pending with reason",
        ),
        _s(
            "3",
            kind="advisory",
            title="Fix PVC / volume reference / StorageClass",
            why="Mount succeeds only when volume is available",
            command=f"oc describe pvc -n {namespace}",
            expected="PVC Bound; mount path valid",
        ),
        _s(
            "4",
            kind="mutate",
            title="Recreate pod after volume fix",
            why="Retry attach/mount",
            command=f"oc delete pod -n {namespace} -l app={name}",
            expected="Pod Running with volume mounted",
            requires_approval=True,
        ),
        _s(
            "5",
            kind="verify",
            title="Confirm pod Ready",
            why="Volume path recovered",
            command=f"oc get pods -n {namespace} -l app={name}",
            expected="Running / Ready",
        ),
    ]


def _playbook_pvc_pending(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Inspect PVC phase and events",
            why="Pending PVC blocks pod mounts",
            command=f"oc get pvc -n {namespace} -o wide",
            expected="Pending PVC named for this app",
        ),
        _s(
            "2",
            kind="read",
            title="Describe PVC provisioning errors",
            why="StorageClass / quota / access mode often blocks bind",
            command=f"oc describe pvc -n {namespace}",
            expected="ProvisioningFailed or similar reason",
        ),
        _s(
            "3",
            kind="advisory",
            title="Fix StorageClass, size, or access mode",
            why="PVC must become Bound",
            command=f"oc edit pvc <name> -n {namespace}",
            expected="PVC Bound",
        ),
        _s(
            "4",
            kind="verify",
            title="Confirm PVC Bound and pods progress",
            why="Workload can mount once Bound",
            command=f"oc get pvc,pods -n {namespace} -l app={name}",
            expected="PVC Bound; pods Running",
        ),
    ]


def _playbook_pod_unschedulable(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Confirm Pending / unschedulable pods",
            why="No node can satisfy constraints or resources",
            command=f"oc get pods -n {namespace} -l app={name} -o wide",
            expected="STATUS=Pending",
        ),
        _s(
            "2",
            kind="read",
            title="Read scheduler events",
            why="Events name the blocker (CPU, taint, affinity)",
            command=f"oc describe pod -n {namespace} -l app={name}",
            expected="FailedScheduling message",
        ),
        _s(
            "3",
            kind="verify",
            title="Check node capacity and taints",
            why="Cluster pressure or taints commonly block scheduling",
            command="oc get nodes -o wide",
            expected="Schedulable nodes with free resources",
        ),
        _s(
            "4",
            kind="advisory",
            title="Relax requests / fix affinity / tolerate taints",
            why="Pod will stay Pending until schedulable",
            command=f"oc edit deploy/{name} -n {namespace}",
            expected="Pod scheduled onto a node",
        ),
        _s(
            "5",
            kind="verify",
            title="Confirm pod Scheduled / Running",
            why="Scheduling recovered",
            command=f"oc get pods -n {namespace} -l app={name} -o wide",
            expected="Running on a node",
        ),
    ]


def _playbook_traffic_http_error(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Confirm Route / Service / Endpoints chain",
            why="HTTP errors can be backend, route, or port issues",
            command=f"oc get route,svc,endpoints -n {namespace} -l app={name}",
            expected="Route admitted; Service present; endpoints ready or empty",
        ),
        _s(
            "2",
            kind="read",
            title="Inspect pod readiness and recent logs",
            why="5xx often comes from app errors or not-Ready pods",
            command=f"oc get pods -n {namespace} -l app={name} && oc logs -n {namespace} -l app={name} --tail=80",
            expected="Ready state + app error lines",
        ),
        _s(
            "3",
            kind="verify",
            title="Check Service targetPort vs containerPort",
            why="Port mismatch yields connection errors through the Route",
            command=f"oc get svc/{name} deploy/{name} -n {namespace} -o yaml",
            expected="Ports aligned",
        ),
        _s(
            "4",
            kind="advisory",
            title="Fix backend / probe / port based on findings",
            why="HTTP probe recovers when the chain is healthy",
            command=f"oc describe route/{name} -n {namespace}",
            expected="Probe returns 2xx",
        ),
        _s(
            "5",
            kind="verify",
            title="Re-check HTTP status via Route",
            why="Confirm recovery after backend fix",
            command=f"oc get route/{name} -n {namespace}",
            expected="Route healthy; probe 2xx",
        ),
    ]


def _playbook_ingress_platform_degraded(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    """Shared ingress/router platform — read-only triage; no app mutate."""
    return [
        _s(
            "1",
            kind="read",
            title="Inspect ingress ClusterOperator",
            why="Shared outages often start at the ingress operator",
            command="oc get clusteroperator ingress",
            expected="Available=True; Degraded=False",
        ),
        _s(
            "2",
            kind="read",
            title="Inspect IngressControllers",
            why="Shards may have unavailable router replicas",
            command="oc get ingresscontroller -n openshift-ingress-operator -o wide",
            expected="Available replicas match desired",
        ),
        _s(
            "3",
            kind="read",
            title="Inspect router pods",
            why="Not-Ready routers drop traffic for many Routes",
            command="oc get pods -n openshift-ingress -o wide",
            expected="Router pods Ready",
        ),
        _s(
            "4",
            kind="verify",
            title="Confirm this app backends are Ready",
            why="Rules out app-local failure when ingress is degraded",
            command=f"oc get pods,endpoints -n {namespace} -l app={name}",
            expected="App pods Ready; endpoints present",
        ),
        _s(
            "5",
            kind="advisory",
            title="Pause or roll back router rollout if image/secret failed",
            why="Failed router rollouts are a common shared-ingress root cause",
            command="oc rollout history deployment -n openshift-ingress",
            expected="Identify bad revision; plan rollback with platform team",
        ),
    ]


def _playbook_rollout_stuck(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Inspect rollout status",
            why="Stuck rollouts leave mixed old/new pods",
            command=f"oc rollout status deploy/{name} -n {namespace} --timeout=10s",
            expected="Progressing message or timeout with reason",
        ),
        _s(
            "2",
            kind="read",
            title="Describe Deployment conditions",
            why="ProgressDeadlineExceeded / replica failures explain the stuck state",
            command=f"oc describe deploy/{name} -n {namespace}",
            expected="Condition reason identified",
        ),
        _s(
            "3",
            kind="verify",
            title="Compare old vs new ReplicaSets",
            why="See which revision is blocked",
            command=f"oc get rs -n {namespace} -l app={name}",
            expected="New RS not becoming ready",
        ),
        _s(
            "4",
            kind="advisory",
            title="Fix blocker or rollback",
            why="Unblock Progressing or return to last good revision",
            command=f"oc rollout undo deploy/{name} -n {namespace}",
            expected="Rollout completes or prior revision healthy",
        ),
        _s(
            "5",
            kind="verify",
            title="Confirm desired == ready",
            why="Rollout recovered",
            command=f"oc get deploy/{name} -n {namespace}",
            expected="READY matches DESIRED",
        ),
    ]


def _playbook_resource_quota_exceeded(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Inspect ResourceQuota usage",
            why="Exceeded quota blocks new pods",
            command=f"oc get resourcequota -n {namespace} -o yaml",
            expected="Used >= hard for CPU/memory/pods/etc.",
        ),
        _s(
            "2",
            kind="read",
            title="Check Forbidden / FailedCreate events",
            why="Events name the quota that blocked create",
            command=f"oc get events -n {namespace} --field-selector reason=FailedCreate",
            expected="exceeded quota message",
        ),
        _s(
            "3",
            kind="advisory",
            title="Free capacity or raise quota / lower requests",
            why="Creates succeed only under hard limits",
            command=f"oc describe resourcequota -n {namespace}",
            expected="Headroom available for this workload",
        ),
        _s(
            "4",
            kind="verify",
            title="Confirm pods can create",
            why="Quota pressure relieved",
            command=f"oc get pods -n {namespace} -l app={name}",
            expected="Pods Pending/Running (not blocked by quota)",
        ),
    ]


def _playbook_network_policy_blocked(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="List NetworkPolicies in the namespace",
            why="Default-deny or tight selectors can block probes/traffic",
            command=f"oc get networkpolicy -n {namespace}",
            expected="Policies that select this app identified",
        ),
        _s(
            "2",
            kind="read",
            title="Inspect policy ingress/egress rules",
            why="Find which rule drops the path",
            command=f"oc get networkpolicy -n {namespace} -o yaml",
            expected="Missing allow for Route/Service/probe source",
        ),
        _s(
            "3",
            kind="advisory",
            title="Add allow rule for required traffic",
            why="Policy must permit router / client / probe paths",
            command=f"oc edit networkpolicy <name> -n {namespace}",
            expected="Traffic allowed; probe succeeds",
        ),
        _s(
            "4",
            kind="verify",
            title="Re-check Route/Service connectivity",
            why="Confirm policy change worked",
            command=f"oc get pods,endpoints -n {namespace} -l app={name}",
            expected="Ready backends; HTTP OK on next scan",
        ),
    ]


def _playbook_pdb_blocks_disruption(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Inspect PodDisruptionBudgets",
            why="PDB can block voluntary disruption / drain / rollout",
            command=f"oc get pdb -n {namespace} -o wide",
            expected="PDB selecting this app with tight minAvailable",
        ),
        _s(
            "2",
            kind="read",
            title="Describe PDB status",
            why="See allowed disruptions = 0",
            command=f"oc describe pdb -n {namespace}",
            expected="Disruptions allowed = 0 or similar",
        ),
        _s(
            "3",
            kind="advisory",
            title="Relax PDB or raise replicas before drain/rollout",
            why="Need spare capacity for disruption",
            command=f"oc edit pdb <name> -n {namespace}",
            expected="Disruptions allowed > 0",
        ),
        _s(
            "4",
            kind="verify",
            title="Re-check PDB and rollout",
            why="Disruption path unblocked",
            command=f"oc get pdb,deploy -n {namespace} -l app={name}",
            expected="Rollout/drain can proceed",
        ),
    ]


def _playbook_service_account_forbidden(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="read",
            title="Identify ServiceAccount used by the workload",
            why="Forbidden often comes from SA/RBAC/SCC",
            command=(
                f"oc get deploy/{name} -n {namespace} "
                f"-o jsonpath={{.spec.template.spec.serviceAccountName}}"
            ),
            expected="SA name identified (or default)",
        ),
        _s(
            "2",
            kind="read",
            title="Inspect Forbidden events / pod errors",
            why="Events name the denied API or SCC",
            command=f"oc describe pod -n {namespace} -l app={name}",
            expected="Forbidden / SCC denial message",
        ),
        _s(
            "3",
            kind="verify",
            title="Check RoleBindings for the SA",
            why="Missing bind = denied actions",
            command=f"oc get rolebinding,scc -n {namespace}",
            expected="Binding or SCC gap identified",
        ),
        _s(
            "4",
            kind="advisory",
            title="Grant required RBAC / SCC or change SA",
            why="Workload needs permission to run as configured",
            command=f"oc adm policy add-scc-to-user <scc> -z <sa> -n {namespace}",
            expected="Pod starts without Forbidden",
        ),
        _s(
            "5",
            kind="mutate",
            title="Recreate pod after RBAC/SCC fix",
            why="Retry admission with updated permissions",
            command=f"oc delete pod -n {namespace} -l app={name}",
            expected="Pod Running",
            requires_approval=True,
        ),
    ]


def _playbook_healthy(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    return [
        _s(
            "1",
            kind="verify",
            title="Confirm pods Ready and endpoints present",
            why="Engine reports healthy — quick sanity check",
            command=f"oc get pods,endpoints -n {namespace} -l app={name}",
            expected="Ready pods and endpoints populated",
        ),
        _s(
            "2",
            kind="advisory",
            title="No remediation required",
            why="Deterministic engine found no failing cause",
            command=None,
            expected="Continue monitoring",
        ),
    ]


def _playbook_generic(*, name: str, namespace: str, evidence: dict) -> list[RemediationStep]:
    diagnosis = evidence.get("diagnosis") or {}
    root = str(diagnosis.get("root_cause") or "unknown")
    actions = diagnosis.get("operator_actions") or []
    steps = [
        _s(
            "1",
            kind="read",
            title="Review failing hops and engine diagnosis",
            why=f"Engine reports root_cause={root}",
            command=f"oc get all -n {namespace} -l app={name}",
            expected="Confirm workload/service/pods state matches dashboard",
        ),
        _s(
            "2",
            kind="read",
            title="Inspect recent warning events",
            why="Events often explain the next concrete check",
            command=f"oc get events -n {namespace} --field-selector involvedObject.name={name}",
            expected="Actionable Warning events related to this app",
        ),
    ]
    idx = 3
    for act in actions[:3]:
        cmd = str(act.get("command") or "").strip()
        risk = str(act.get("risk") or "").lower()
        is_mutate = any(tok in cmd for tok in ("delete pod", " oc scale", "oc scale ")) or risk in {
            "write",
            "delete",
            "mutate",
        }
        steps.append(
            _s(
                str(idx),
                kind="mutate" if is_mutate else "advisory",
                title=str(act.get("action") or "Engine recommended action"),
                why=str(act.get("reason") or "From deterministic operator_actions"),
                command=cmd or None,
                expected="Follow engine guidance, then re-check app status",
                requires_approval=bool(is_mutate and cmd),
            )
        )
        idx += 1
    steps.append(
        _s(
            str(idx),
            kind="verify",
            title="Re-check app health after actions",
            why="Confirm the failure cleared",
            command=f"oc get pods,svc,endpoints -n {namespace} -l app={name}",
            expected="Pods Ready and endpoints present (as applicable)",
        )
    )
    return steps


def _enrich_results(steps: list[RemediationStep], evidence: dict) -> list[RemediationStep]:
    """Attach known evidence snippets as step results (pack-only; RP3 live reads overwrite)."""
    triage = evidence.get("startup_triage") or {}
    logs = triage.get("log_snippets") or []
    events = evidence.get("warning_events") or []
    diagnosis = evidence.get("diagnosis") or {}

    out: list[RemediationStep] = []
    for step in steps:
        data = step.model_dump()
        if step.id == "1" and diagnosis.get("evidence"):
            facts = diagnosis.get("evidence") or []
            if facts:
                first = facts[0]
                detail = first.get("fact") if isinstance(first, dict) else str(first)
                data["result"] = str(detail)[:240]
                data["status"] = "done"
        if step.kind == "read" and "log" in step.title.lower() and logs:
            data["result"] = str(logs[0])[:240]
            data["status"] = "done"
        if "event" in step.title.lower() and events:
            ev = events[0]
            data["result"] = f"{ev.get('reason')}: {ev.get('message')}"[:240]
            data["status"] = "done"
        out.append(RemediationStep.model_validate(data))
    return out


def _default_summary(root: str, name: str, namespace: str) -> str:
    return (
        f"Troubleshooting plan for {name} in {namespace} "
        f"(engine root_cause={root}). Follow steps in order; "
        f"Approve is required only for delete-pod / scale mutations."
    )


_PLAYBOOKS: dict[str, PlaybookFn] = {
    # Tier-1
    "crash_loop": _playbook_crash_loop,
    "oom_killed": _playbook_oom_killed,
    "image_pull": _playbook_image_pull,
    "image_pull_secret_missing": _playbook_image_pull_secret_missing,
    "selector_mismatch": _playbook_selector_mismatch,
    "scaled_to_zero": _playbook_scaled_to_zero,
    "no_pods": _playbook_no_pods,
    "readiness_failing": _playbook_readiness_failing,
    "port_mismatch": _playbook_port_mismatch,
    "route_not_admitted": _playbook_route_not_admitted,
    "route_missing": _playbook_route_missing,
    "route_tls_misconfigured": _playbook_route_tls_misconfigured,
    "config_key_missing": _playbook_config_key_missing,
    "secret_key_missing": _playbook_secret_key_missing,
    "volume_mount_failed": _playbook_volume_mount_failed,
    "pvc_pending": _playbook_pvc_pending,
    "pod_unschedulable": _playbook_pod_unschedulable,
    "traffic_http_error": _playbook_traffic_http_error,
    "ingress_platform_degraded": _playbook_ingress_platform_degraded,
    "healthy": _playbook_healthy,
    # Tier-2 / platform
    "rollout_stuck": _playbook_rollout_stuck,
    "resource_quota_exceeded": _playbook_resource_quota_exceeded,
    "network_policy_blocked": _playbook_network_policy_blocked,
    "pdb_blocks_disruption": _playbook_pdb_blocks_disruption,
    "service_account_forbidden": _playbook_service_account_forbidden,
}

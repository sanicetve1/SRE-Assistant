"""Phase 9A detectors — pure analysis helpers for the deterministic engine."""

from __future__ import annotations

from typing import Any


def analyze_selector_match(
    service: dict | None,
    namespace_pods: list[dict],
    workload: dict | None = None,
) -> dict[str, Any]:
    """Compare Service.spec.selector to pod / workload template labels (9A.1)."""
    out: dict[str, Any] = {
        "selector_mismatch": False,
        "service_selector": {},
        "selector_matched_count": 0,
        "selector_mismatch_detail": None,
        "workload_template_labels": {},
    }
    if not service:
        return out
    selector = dict((service.get("spec") or {}).get("selector") or {})
    out["service_selector"] = selector
    if not selector:
        return out

    matched = [
        p
        for p in namespace_pods
        if _labels_match((p.get("metadata") or {}).get("labels") or {}, selector)
    ]
    out["selector_matched_count"] = len(matched)
    if matched:
        return out

    tmpl = _workload_template_labels(workload)
    out["workload_template_labels"] = tmpl
    desired = ((workload or {}).get("spec") or {}).get("replicas")
    if desired == 0:
        # Scaled to zero — not a selector bug.
        return out

    if tmpl and not _labels_match(tmpl, selector):
        missing = {k: v for k, v in selector.items() if tmpl.get(k) != v}
        out["selector_mismatch"] = True
        out["selector_mismatch_detail"] = (
            f"Service selector { _fmt_labels(selector) } matches 0 pods; "
            f"workload template labels { _fmt_labels(tmpl) } differ "
            f"(mismatch keys: { _fmt_labels(missing) })"
        )
        return out

    if desired is not None and desired > 0:
        out["selector_mismatch"] = True
        out["selector_mismatch_detail"] = (
            f"Service selector { _fmt_labels(selector) } matches 0 pods "
            f"while workload desired replicas={desired}"
        )
        return out

    # No workload signal: still flag empty selector match when endpoints would be empty.
    out["selector_mismatch"] = True
    out["selector_mismatch_detail"] = (
        f"Service selector { _fmt_labels(selector) } matches 0 pods in namespace"
    )
    return out


def analyze_route_admission(route: dict | None) -> dict[str, Any]:
    """Extract OpenShift Route admission status + router message (9A.2)."""
    out: dict[str, Any] = {
        "route_admitted": None,
        "route_admission_reason": None,
        "route_admission_message": None,
        "route_host": None,
    }
    if not route:
        return out
    spec = route.get("spec") or {}
    out["route_host"] = spec.get("host")
    ingress = (route.get("status") or {}).get("ingress") or []
    if not ingress:
        out["route_admitted"] = False
        out["route_admission_reason"] = "NoIngress"
        out["route_admission_message"] = "Route has no status.ingress (not admitted yet)"
        return out

    for ing in ingress:
        for cond in ing.get("conditions") or []:
            if cond.get("type") != "Admitted":
                continue
            admitted = cond.get("status") == "True"
            out["route_admitted"] = admitted
            out["route_admission_reason"] = cond.get("reason") or (
                "Admitted" if admitted else "NotAdmitted"
            )
            out["route_admission_message"] = cond.get("message") or None
            return out

    # Ingress present but no Admitted condition — treat as unknown/soft fail.
    out["route_admitted"] = False
    out["route_admission_reason"] = "MissingAdmittedCondition"
    out["route_admission_message"] = "Route ingress present without Admitted=True"
    return out


def analyze_port_alignment(
    service: dict | None,
    matched_pods: list[dict],
) -> dict[str, Any]:
    """Validate Service targetPort against container ports (9A.3)."""
    out: dict[str, Any] = {
        "port_mismatch": False,
        "port_mismatch_detail": None,
        "service_ports": [],
        "container_ports": [],
    }
    if not service or not matched_pods:
        return out

    svc_ports = (service.get("spec") or {}).get("ports") or []
    targets: list[Any] = []
    for p in svc_ports:
        tp = p.get("targetPort", p.get("port"))
        targets.append(tp)
        out["service_ports"].append(
            {"port": p.get("port"), "targetPort": tp, "name": p.get("name")}
        )

    container_ports: list[dict[str, Any]] = []
    numeric_ports: set[int] = set()
    named_ports: set[str] = set()
    for pod in matched_pods:
        for c in (pod.get("spec") or {}).get("containers") or []:
            for cp in c.get("ports") or []:
                container_ports.append(
                    {
                        "container": c.get("name"),
                        "containerPort": cp.get("containerPort"),
                        "name": cp.get("name"),
                    }
                )
                if cp.get("containerPort") is not None:
                    try:
                        numeric_ports.add(int(cp["containerPort"]))
                    except (TypeError, ValueError):
                        pass
                if cp.get("name"):
                    named_ports.add(str(cp["name"]))
    out["container_ports"] = container_ports[:20]

    if not targets or (not numeric_ports and not named_ports):
        return out

    mismatches: list[str] = []
    for tp in targets:
        if tp is None:
            continue
        if isinstance(tp, int) or (isinstance(tp, str) and tp.isdigit()):
            n = int(tp)
            if numeric_ports and n not in numeric_ports:
                mismatches.append(f"targetPort {n} not in containerPorts {sorted(numeric_ports)}")
        elif isinstance(tp, str):
            if named_ports and tp not in named_ports and not numeric_ports:
                mismatches.append(f"targetPort name '{tp}' not found on containers")
            elif named_ports and tp not in named_ports:
                # Name not found; only fail if no numeric fallback ambiguity
                mismatches.append(
                    f"targetPort name '{tp}' not in container port names {sorted(named_ports)}"
                )

    if mismatches:
        out["port_mismatch"] = True
        out["port_mismatch_detail"] = "; ".join(mismatches[:3])
    return out


def extract_container_terminations(pods: list[dict]) -> list[dict[str, Any]]:
    """Last termination reason/exit code per container (9A.4 / 9A.5)."""
    rows: list[dict[str, Any]] = []
    for pod in pods:
        pname = (pod.get("metadata") or {}).get("name") or "?"
        for cs in _container_statuses(pod):
            cname = cs.get("name") or "?"
            state = cs.get("state") or {}
            last = cs.get("lastState") or cs.get("last_state") or {}
            for block_name, block in (
                ("state", state.get("terminated") or {}),
                ("lastState", (last.get("terminated") or {})),
            ):
                if not block:
                    continue
                reason = block.get("reason")
                exit_code = block.get("exitCode")
                if exit_code is None:
                    exit_code = block.get("exit_code")
                if reason is None and exit_code is None:
                    continue
                # Normalize OOM via exit 137
                if exit_code == 137 and not reason:
                    reason = "OOMKilled"
                if exit_code == 137 and reason and reason != "OOMKilled":
                    reason = "OOMKilled"
                rows.append(
                    {
                        "pod": pname,
                        "container": cname,
                        "source": block_name,
                        "reason": reason,
                        "exit_code": exit_code,
                    }
                )
    return rows


def _labels_match(labels: dict, selector: dict) -> bool:
    return all(labels.get(k) == v for k, v in selector.items())


def _workload_template_labels(workload: dict | None) -> dict[str, str]:
    if not workload:
        return {}
    spec = workload.get("spec") or {}
    # Deployment / STS
    tmpl = ((spec.get("template") or {}).get("metadata") or {}).get("labels") or {}
    if tmpl:
        return dict(tmpl)
    # Some CRDs nest under spec.jobTemplate etc. — ignore for now.
    return {}


def _fmt_labels(labels: dict) -> str:
    if not labels:
        return "{}"
    return ",".join(f"{k}={v}" for k, v in sorted(labels.items()))


def _container_statuses(pod: dict) -> list[dict]:
    status = pod.get("status") or {}
    return status.get("containerStatuses") or status.get("container_statuses") or []

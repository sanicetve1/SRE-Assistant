"""Deterministic startup-failure triage from pod state, events, and logs."""

from __future__ import annotations

import re
from typing import Any

from app import config as app_config
from app.scanner.enrichment.access import guarded_call
from app.schemas.app_resources import StartupTriage, StartupTriageFinding

_LOG_MAX_CHARS = 1200


def build_startup_triage(
    *,
    namespace: str,
    app_name: str,
    client: Any,
    overall_status: str,
    matched_pods: list[dict],
    app_events: list[dict] | None,
    include_logs: bool = True,
) -> StartupTriage | None:
    """Build startup triage only for failing/warning apps."""
    if not getattr(app_config, "DASHBOARD_STARTUP_TRIAGE", True):
        return None
    if overall_status not in {"fail", "warn", "degraded"}:
        return None

    triage = StartupTriage(state="ok")
    warnings = [ev for ev in (app_events or []) if ev.get("type") == "Warning"]
    log_snippets: list[str] = []
    if include_logs:
        log_snippets, log_note = _collect_log_snippets(
            namespace=namespace,
            client=client,
            pods=matched_pods,
        )
        triage.log_snippets = log_snippets
        if log_note:
            triage.note = log_note
    else:
        triage.note = "log tails skipped (smart enrichment)"

    findings: list[StartupTriageFinding] = []
    findings.extend(_find_from_pods(matched_pods))
    findings.extend(_find_from_events(warnings))
    findings.extend(_find_from_logs(log_snippets))

    # Stable de-dupe and sort by severity/confidence.
    uniq: dict[str, StartupTriageFinding] = {}
    for f in findings:
        prev = uniq.get(f.code)
        if prev is None or f.confidence > prev.confidence:
            uniq[f.code] = f
    ordered = sorted(
        uniq.values(),
        key=lambda f: (_sev_rank(f.severity), -float(f.confidence)),
    )
    triage.findings = ordered[:4]
    triage.top_reason = ordered[0].title if ordered else None
    return triage


def _collect_log_snippets(
    *,
    namespace: str,
    client: Any,
    pods: list[dict],
) -> tuple[list[str], str | None]:
    read_log = getattr(client, "read_pod_logs", None) if client is not None else None
    if read_log is None:
        return [], "Pod log API not supported by client"

    snippets: list[str] = []
    note: str | None = None
    tail_lines = max(10, int(getattr(app_config, "DASHBOARD_LOG_TAIL_LINES", 50)))
    max_pods = max(1, int(getattr(app_config, "DASHBOARD_TRIAGE_MAX_PODS", 2)))
    for pod in (pods or [])[:max_pods]:
        pod_name = ((pod.get("metadata") or {}).get("name") or "").strip()
        if not pod_name:
            continue
        state, text, err = guarded_call(
            read_log,
            namespace,
            pod_name,
            tail_lines=tail_lines,
        )
        if state != "ok":
            note = err or ("Access denied (RBAC)" if state == "rbac_denied" else "log read unavailable")
            continue
        snippet = _compact_log(str(text or ""))
        if snippet:
            snippets.append(f"{pod_name}: {snippet}")
    return snippets[:3], note


def _find_from_pods(pods: list[dict]) -> list[StartupTriageFinding]:
    out: list[StartupTriageFinding] = []
    if not pods:
        out.append(
            StartupTriageFinding(
                code="no_pods",
                title="No pods created for this app",
                confidence=0.95,
                severity="critical",
                summary="Service selector has no backing pods or workload replicas are zero.",
                recommendation="Check Deployment/StatefulSet replicas, selectors, and rollout status.",
            )
        )
        return out

    reasons: list[str] = []
    for pod in pods:
        for cs in ((pod.get("status") or {}).get("containerStatuses") or []):
            waiting = ((cs.get("state") or {}).get("waiting") or {}).get("reason")
            terminated = ((cs.get("state") or {}).get("terminated") or {}).get("reason")
            if waiting:
                reasons.append(str(waiting))
            if terminated:
                reasons.append(str(terminated))
    blob = " ".join(reasons).lower()
    if "imagepullbackoff" in blob or "errimagepull" in blob:
        out.append(_mk("image_pull", "Image pull failure", 0.98, "critical", "Image cannot be pulled.", reasons))
    if "crashloopbackoff" in blob:
        out.append(_mk("crash_loop", "Crash loop on startup", 0.96, "critical", "Container starts then exits repeatedly.", reasons))
    if "oomkilled" in blob:
        out.append(_mk("oom_killed", "Out-of-memory kill", 0.97, "critical", "Container is killed by memory pressure.", reasons))
    if "createcontainerconfigerror" in blob:
        out.append(_mk("config_error", "Container config error", 0.95, "high", "Missing/invalid config or secret reference.", reasons))
    return out


def _find_from_events(events: list[dict]) -> list[StartupTriageFinding]:
    out: list[StartupTriageFinding] = []
    if not events:
        return out
    lines = [f"{e.get('reason', '')}: {e.get('message', '')}".strip() for e in events]
    blob = " ".join(lines).lower()
    if "exceeded quota" in blob:
        out.append(_mk("quota", "Namespace quota exceeded", 0.96, "high", "Namespace quota blocks pod startup.", lines))
    if "failedmount" in blob or "unable to attach or mount volumes" in blob:
        out.append(_mk("volume_mount", "Volume mount failure", 0.94, "high", "PVC/volume could not mount.", lines))
    if "readiness probe failed" in blob or "liveness probe failed" in blob:
        out.append(_mk("probe_failed", "Probe failures", 0.91, "high", "Startup/readiness probes are failing.", lines))
    if "failedscheduling" in blob or "0/" in blob and "nodes are available" in blob:
        out.append(_mk("scheduling", "Scheduling constraints", 0.9, "high", "Pod cannot be scheduled on available nodes.", lines))
    if "back-off restarting failed container" in blob:
        out.append(_mk("crash_loop", "Crash loop on startup", 0.93, "critical", "Kubernetes reports repeated container restarts.", lines))
    return out


def _find_from_logs(snippets: list[str]) -> list[StartupTriageFinding]:
    out: list[StartupTriageFinding] = []
    if not snippets:
        return out
    blob = " ".join(snippets).lower()
    patterns = [
        ("db_conn", "Database connection failure", r"(connection refused|timeout|could not connect|dial tcp)", 0.88, "high", "App cannot reach its database/service dependency."),
        ("auth", "Authentication/authorization error", r"(unauthorized|forbidden|permission denied|access denied)", 0.86, "high", "App startup blocked by authz/authn failure."),
        ("config_missing", "Missing configuration value", r"(missing key|keyerror|config.*not found|env var.*not set)", 0.9, "high", "Required configuration key/value is missing."),
        ("tls", "TLS/certificate error", r"(x509|certificate|tls handshake|unknown authority)", 0.87, "high", "TLS trust/certificate issue during startup."),
        ("port_bind", "Port bind conflict", r"(address already in use|bind:.*in use)", 0.82, "medium", "Process cannot bind to requested port."),
        ("stack_trace", "Application stack / fatal error", r"(traceback \(most recent|exception:|fatal error|panic:|oomkilled|out of memory)", 0.91, "critical", "Logs show a stack trace or fatal runtime error."),
    ]
    for code, title, rx, conf, sev, summary in patterns:
        if re.search(rx, blob):
            out.append(
                StartupTriageFinding(
                    code=code,
                    title=title,
                    confidence=conf,
                    severity=sev,  # type: ignore[arg-type]
                    summary=summary,
                    evidence=_pick_matching_lines(snippets, rx),
                    recommendation=_default_reco(code),
                )
            )
    return out


def _mk(code: str, title: str, confidence: float, severity: str, summary: str, evidence_lines: list[str]) -> StartupTriageFinding:
    return StartupTriageFinding(
        code=code,
        title=title,
        confidence=confidence,
        severity=severity,  # type: ignore[arg-type]
        summary=summary,
        evidence=evidence_lines[:3],
        recommendation=_default_reco(code),
    )


def _compact_log(text: str) -> str:
    """Prefer stack/fatal lines; keep bounded length (E5)."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if not lines:
        return ""
    interesting = [
        ln
        for ln in lines
        if re.search(
            r"(exception|traceback|fatal|oom|out of memory|panic|error|stderr|connection refused|failed)",
            ln,
            re.I,
        )
    ]
    chosen = interesting[-8:] if interesting else lines[-6:]
    one = " | ".join(chosen)
    return one[:_LOG_MAX_CHARS]


def _pick_matching_lines(snippets: list[str], pattern: str) -> list[str]:
    out: list[str] = []
    rx = re.compile(pattern, re.I)
    for s in snippets:
        if rx.search(s):
            out.append(s[:220])
    return out[:3]


def _sev_rank(sev: str) -> int:
    return {"critical": 0, "high": 1, "medium": 2}.get(sev, 3)


def _default_reco(code: str) -> str:
    if code in {"image_pull"}:
        return "Validate image tag, registry auth, and pull secret in this namespace."
    if code in {"crash_loop", "probe_failed"}:
        return "Inspect pod logs and startup probes; verify app boots before probe deadlines."
    if code in {"oom_killed"}:
        return "Increase memory requests/limits or reduce startup memory footprint."
    if code in {"config_error", "config_missing"}:
        return "Check referenced ConfigMap/Secret keys and container env/volume mappings."
    if code in {"quota", "scheduling"}:
        return "Check namespace quota/headroom and node scheduling constraints."
    if code in {"db_conn", "tls", "auth"}:
        return "Validate dependency endpoint, credentials, and network policy reachability."
    if code in {"volume_mount"}:
        return "Check PVC status, storage class, and volume mount references."
    return "Inspect app events and pod logs for startup blockers."

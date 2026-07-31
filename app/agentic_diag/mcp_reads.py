"""RP3 — live read-only MCP investigation for remediation playbook steps."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Awaitable, Callable
from typing import Any

from app.agentic_diag.policy import ensure_allowed, ensure_budget
from app.schemas.agentic_diag import RemediationPlan, RemediationStep

logger = logging.getLogger(__name__)

CallToolFn = Callable[[str, dict], Awaitable[Any]]
ProgressFn = Callable[[RemediationPlan, int], Awaitable[None]]

_RESULT_MAX = 480


def summarize_tool_output(output: Any, *, max_len: int = _RESULT_MAX) -> str:
    """Turn MCP output into a short UI-safe step result."""
    if output is None:
        return "(empty)"
    if isinstance(output, (bytes, bytearray)):
        output = output.decode("utf-8", errors="replace")
    if isinstance(output, str):
        text = output.strip()
    elif isinstance(output, dict):
        text = _summarize_dict(output)
    elif isinstance(output, list):
        text = json.dumps(output, default=str)
    else:
        text = str(output)
    # Strip accidental bytes repr like b'...'
    if text.startswith("b'") and text.endswith("'"):
        text = text[2:-1]
    if text.startswith('b"') and text.endswith('"'):
        text = text[2:-1]
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        return text[: max_len - 1] + "…"
    return text or "(empty)"


def pick_pod_name(pods_output: Any, app: str) -> str | None:
    """Prefer a pod whose name matches the app; else first item."""
    items = _pod_items(pods_output)
    if not items:
        return None
    app_l = (app or "").lower()
    for item in items:
        name = str((item.get("metadata") or {}).get("name") or "")
        labels = (item.get("metadata") or {}).get("labels") or {}
        label_app = str(labels.get("app") or labels.get("app.kubernetes.io/name") or "")
        if app_l and (app_l in name.lower() or label_app.lower() == app_l):
            return name
    return str((items[0].get("metadata") or {}).get("name") or "") or None


def map_step_to_tool(
    step: RemediationStep,
    *,
    namespace: str,
    app: str,
    pod_name: str | None,
) -> tuple[str, dict] | None:
    """Map a read/verify playbook step to an allowlisted MCP tool call."""
    if step.kind not in {"read", "verify"}:
        return None

    title = (step.title or "").lower()
    cmd = (step.command or "").lower()

    if "log" in title or "oc logs" in cmd:
        if pod_name:
            return "pods_log", {"name": pod_name, "namespace": namespace}
        return "pods_list", {"namespace": namespace}

    if "event" in title:
        return "events_list", {"namespace": namespace}

    if "endpoint" in title or "endpoints" in cmd:
        return "resources_get", {
            "apiVersion": "v1",
            "kind": "Endpoints",
            "name": app,
            "namespace": namespace,
        }

    if "secret" in title and "pull" in title and "mount" not in title:
        return "resources_list", {
            "apiVersion": "v1",
            "kind": "Secret",
            "namespace": namespace,
        }

    if "secret" in title and "mount" not in title and "configmap" not in title:
        return "resources_list", {
            "apiVersion": "v1",
            "kind": "Secret",
            "namespace": namespace,
        }

    if (
        "service selector" in title
        or "inspect service" in title
        or re.search(r"\bget svc/", cmd)
        or "oc get svc/" in cmd
    ):
        return "resources_get", {
            "apiVersion": "v1",
            "kind": "Service",
            "name": app,
            "namespace": namespace,
        }

    if any(
        tok in title
        for tok in (
            "deploy",
            "workload",
            "image reference",
            "configmap",
            "memory limit",
            "pull secret on the service account",
            "imagepullsecrets",
            "volume mounts",
        )
    ) or "deploy/" in cmd:
        return "resources_get", {
            "apiVersion": "apps/v1",
            "kind": "Deployment",
            "name": app,
            "namespace": namespace,
        }

    if any(
        tok in title
        for tok in (
            "termination",
            "exit code",
            "imagepull",
            "errimage",
            "describe pod",
            "pod / workload",
            "template labels",
            "pods matching",
            "confirm image",
            "confirm last",
        )
    ) or "describe pod" in cmd:
        if pod_name:
            return "pods_get", {"name": pod_name, "namespace": namespace}
        return "pods_list", {"namespace": namespace}

    if "pod" in title or "oc get pod" in cmd or "oc get pods" in cmd:
        return "pods_list", {"namespace": namespace}

    # Safe default for remaining verify/read steps.
    return "pods_list", {"namespace": namespace}


async def run_live_reads(
    plan: RemediationPlan,
    *,
    namespace: str,
    app: str,
    used_calls: int = 0,
    call_tool: CallToolFn | None = None,
    on_progress: ProgressFn | None = None,
) -> tuple[RemediationPlan, int]:
    """Execute read/verify steps via MCP; mutate/advisory stay suggested/blocked."""
    if call_tool is None:
        call_tool = _default_call_tool

    used = used_calls
    pod_name: str | None = None
    cache: dict[tuple[str, str], Any] = {}
    steps_out: list[RemediationStep] = []

    # Seed: discover a pod once (counts toward budget).
    try:
        ensure_budget(used)
        ensure_allowed("pods_list")
        pods = await call_tool("pods_list", {"namespace": namespace})
        used += 1
        cache[("pods_list", namespace)] = pods
        pod_name = pick_pod_name(pods, app)
    except Exception as exc:
        logger.warning("live MCP pods_list failed: %s", exc)

    for step in plan.steps:
        data = step.model_dump()
        if step.kind not in {"read", "verify"}:
            steps_out.append(RemediationStep.model_validate(data))
            continue

        mapped = map_step_to_tool(
            step, namespace=namespace, app=app, pod_name=pod_name
        )
        if mapped is None:
            steps_out.append(RemediationStep.model_validate(data))
            continue

        tool, args = mapped
        # If logs needed a pod we didn't have, retry after discovery.
        if tool == "pods_list" and "log" in (step.title or "").lower() and pod_name:
            tool, args = "pods_log", {"name": pod_name, "namespace": namespace}

        cache_key = (tool, json.dumps(args, sort_keys=True, default=str))
        try:
            if cache_key in cache:
                raw = cache[cache_key]
            else:
                ensure_allowed(tool)
                ensure_budget(used)
                data["status"] = "running"
                steps_out_preview = steps_out + [RemediationStep.model_validate(data)]
                if on_progress:
                    await on_progress(
                        plan.model_copy(update={"steps": steps_out_preview}),
                        used,
                    )
                raw = await call_tool(tool, args)
                used += 1
                cache[cache_key] = raw
                if tool in {"pods_list", "pods_list_in_namespace"} and not pod_name:
                    pod_name = pick_pod_name(raw, app)
            data["result"] = summarize_tool_output(raw)
            data["status"] = "done"
        except Exception as exc:
            msg = str(exc)
            if "budget exhausted" in msg.lower():
                data["status"] = "skipped"
                data["result"] = "Skipped — MCP read budget exhausted"
                steps_out.append(RemediationStep.model_validate(data))
                # Mark remaining read/verify as skipped for budget.
                for rest in plan.steps[len(steps_out) :]:
                    rd = rest.model_dump()
                    if rest.kind in {"read", "verify"} and rd.get("status") == "suggested":
                        rd["status"] = "skipped"
                        rd["result"] = "Skipped — MCP read budget exhausted"
                    steps_out.append(RemediationStep.model_validate(rd))
                updated = plan.model_copy(update={"steps": steps_out})
                if on_progress:
                    await on_progress(updated, used)
                return updated, used
            data["status"] = "done"
            data["result"] = f"MCP read failed: {msg}"[:_RESULT_MAX]
            logger.warning("live MCP %s failed for step %s: %s", tool, step.id, exc)

        steps_out.append(RemediationStep.model_validate(data))
        updated = plan.model_copy(update={"steps": steps_out + list(plan.steps[len(steps_out) :])})
        if on_progress:
            await on_progress(updated, used)

    return plan.model_copy(update={"steps": steps_out}), used


async def _default_call_tool(tool: str, args: dict) -> Any:
    """Prefer the agent's authenticated kube client; fall back to MCP if needed."""
    import asyncio

    from app.agentic_diag.cluster_reads import cluster_call_tool

    try:
        return await asyncio.to_thread(cluster_call_tool, tool, args)
    except Exception as cluster_exc:
        logger.warning(
            "cluster read %s failed (%s); trying MCP fallback",
            tool,
            cluster_exc,
        )
        from app.tools.providers.ocp_mcp import OCPMCPProvider

        provider = _provider_singleton()
        return await provider.call_tool(tool, args)


_PROVIDER: Any = None


def _provider_singleton() -> Any:
    global _PROVIDER
    if _PROVIDER is None:
        from app.tools.providers.ocp_mcp import OCPMCPProvider

        _PROVIDER = OCPMCPProvider()
    return _PROVIDER


def _pod_items(output: Any) -> list[dict]:
    if isinstance(output, dict):
        items = output.get("items")
        if isinstance(items, list):
            return [i for i in items if isinstance(i, dict)]
        if output.get("kind") == "Pod":
            return [output]
    if isinstance(output, list):
        return [i for i in output if isinstance(i, dict)]
    return []


def _summarize_dict(obj: dict) -> str:
    kind = str(obj.get("kind") or "")
    meta = obj.get("metadata") or {}
    name = str(meta.get("name") or "?")
    labels = meta.get("labels") if isinstance(meta.get("labels"), dict) else {}
    spec = obj.get("spec") if isinstance(obj.get("spec"), dict) else {}
    status = obj.get("status") if isinstance(obj.get("status"), dict) else {}

    # Endpoints — prefer ready/not-ready address counts over raw JSON.
    subsets = obj.get("subsets")
    if subsets is not None or kind == "Endpoints" or (
        "endpoints.kubernetes.io/managed-by" in (meta.get("annotations") or {})
    ):
        ready_ips: list[str] = []
        not_ready = 0
        for subset in subsets or []:
            if not isinstance(subset, dict):
                continue
            for addr in subset.get("addresses") or []:
                if isinstance(addr, dict) and addr.get("ip"):
                    ready_ips.append(str(addr["ip"]))
            not_ready += len(subset.get("notReadyAddresses") or [])
        if not ready_ips and not_ready == 0:
            return f"Endpoints={name} ready=0 (empty — no backends selected)"
        return (
            f"Endpoints={name} ready={len(ready_ips)}"
            + (f" ips={ready_ips[:3]}" if ready_ips else "")
            + (f" notReady={not_ready}" if not_ready else "")
        )

    # Deployment / workload before Service — both may have spec.selector.
    tmpl = spec.get("template") if isinstance(spec.get("template"), dict) else None
    tmpl_labels = (
        ((tmpl.get("metadata") or {}).get("labels")) if tmpl else None
    )
    image = _first_image(obj)
    if tmpl is not None or kind == "Deployment":
        parts = [f"{kind or 'Deployment'}={name}"]
        if tmpl_labels:
            parts.append(f"podLabels={json.dumps(tmpl_labels, default=str)}")
        if image:
            parts.append(f"image={image}")
        ready = status.get("readyReplicas")
        replicas = status.get("replicas")
        if ready is not None or replicas is not None:
            parts.append(f"ready={ready}/{replicas}")
        return " ".join(parts)

    # Service selector (kind often missing from client dicts).
    sel = spec.get("selector")
    if sel is not None and (
        kind == "Service"
        or spec.get("ports") is not None
        or "clusterIP" in spec
        or "cluster_ip" in spec
    ):
        return f"Service={name} selector={json.dumps(sel, default=str)}"

    if kind == "List" or "items" in obj:
        items = obj.get("items") or []
        if not items:
            return obj.get("summary") or f"Empty {kind or 'list'}"
        bits = []
        for it in items[:5]:
            if not isinstance(it, dict):
                continue
            iname = (it.get("metadata") or {}).get("name") or it.get("name") or "?"
            phase = (it.get("status") or {}).get("phase")
            waiting = _waiting_reason(it)
            ilabels = (it.get("metadata") or {}).get("labels") or {}
            if waiting:
                bits.append(f"{iname} ({waiting})")
            elif phase:
                label_app = ilabels.get("app") if isinstance(ilabels, dict) else None
                extra = f" app={label_app}" if label_app else ""
                bits.append(f"{iname} phase={phase}{extra}")
            else:
                bits.append(str(iname))
        extra = f" +{len(items) - 5} more" if len(items) > 5 else ""
        return f"{len(items)} item(s): " + ", ".join(bits) + extra

    if kind == "Pod" or str(obj.get("kind") or "").lower() == "pod":
        phase = status.get("phase") or "?"
        waiting = _waiting_reason(obj)
        term = _terminated_summary(obj)
        parts = [f"pod={name}", f"phase={phase}"]
        if labels.get("app"):
            parts.append(f"labels.app={labels.get('app')}")
        if waiting:
            parts.append(waiting)
        if term:
            parts.append(term)
        return "; ".join(parts)

    if kind in {"Secret"} or obj.get("apiVersion"):
        if image:
            return f"{kind or 'resource'}={name} image={image}"
        ready = status.get("readyReplicas")
        replicas = status.get("replicas")
        if ready is not None or replicas is not None:
            return f"{kind or 'resource'}={name} ready={ready}/{replicas}"
        if sel is not None:
            return f"{kind or 'resource'}={name} selector={json.dumps(sel, default=str)}"
        return f"{kind or 'resource'}={name}"

    if meta and status and not kind:
        if image:
            return f"resource={name} image={image}"
        if tmpl_labels:
            return f"resource={name} podLabels={json.dumps(tmpl_labels, default=str)}"
        return f"resource={name}"

    return json.dumps(obj, default=str)


def _waiting_reason(pod: dict) -> str | None:
    for cs in (pod.get("status") or {}).get("containerStatuses") or []:
        waiting = ((cs.get("state") or {}).get("waiting")) or {}
        reason = waiting.get("reason")
        if reason:
            msg = waiting.get("message") or ""
            return f"{reason}: {msg}".strip(": ")
    return None


def _terminated_summary(pod: dict) -> str | None:
    for cs in (pod.get("status") or {}).get("containerStatuses") or []:
        term = ((cs.get("lastState") or {}).get("terminated")) or {}
        if term.get("reason") or term.get("exitCode") is not None:
            return (
                f"lastExit={term.get('exitCode')} reason={term.get('reason')}"
            )
    return None


def _first_image(obj: dict) -> str | None:
    containers = (
        ((obj.get("spec") or {}).get("template") or {}).get("spec") or {}
    ).get("containers") or (obj.get("spec") or {}).get("containers") or []
    for c in containers:
        if isinstance(c, dict) and c.get("image"):
            return str(c["image"])
    return None

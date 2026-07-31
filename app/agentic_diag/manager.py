"""In-memory background job manager for dashboard agentic diagnosis."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import time

from app import config as app_config
from app.agentic_diag.evidence_pack import build_evidence_pack
from app.agentic_diag.llm_reasoner import reason_over_evidence
from app.agentic_diag.policy import READONLY_ALLOWLIST, ensure_allowed, ensure_budget
from app.agentic_diag.redis_store import RedisJobStore
from app.agentic_diag.sufficiency import (
    assess_sufficiency,
    select_targeted_reads,
    upgrade_llm_if_advisory,
)
from app.schemas.agentic_diag import AgenticApprovalRequest, AgenticEvidence, AgenticFinding, AgenticStep
from app.schemas.agentic_diag import AgenticDiagResult
from app.agentic_diag.playbooks import build_remediation_plan, first_mutate_step
from app.agentic_diag.mcp_reads import run_live_reads


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _is_failed(overall_status: str) -> bool:
    return overall_status in {"fail", "warn", "degraded", "no_access", "unavailable"}


@dataclass
class _Job:
    key: str
    scan_id: str
    namespace: str
    app: str
    overall_status: str
    status: str = "queued"
    retries_used: int = 0
    mcp_calls_used: int = 0
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
    findings: list[dict] | None = None
    app_payload: dict | None = None
    shared_evidence: dict | None = None
    steps: list[dict] | None = None
    current_step: str | None = None
    approval: dict | None = None
    remediation_plan: dict | None = None


class AgenticDiagManager:
    def __init__(self) -> None:
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._jobs: dict[str, _Job] = {}
        self._shared_by_scan: dict[str, dict] = {}
        self._latest_by_app: dict[str, str] = {}
        self._workers: list[asyncio.Task] = []
        self._lock = asyncio.Lock()
        self._redis = RedisJobStore()
        self._metrics = {
            "queued": 0,
            "running": 0,
            "complete": 0,
            "error": 0,
            "timeout": 0,
            "cancelled": 0,
            "mcp_calls_total": 0,
        }
        self._created_at_mono: dict[str, float] = {}

    @property
    def enabled(self) -> bool:
        return bool(app_config.DASHBOARD_AGENTIC_DIAG)

    async def start(self) -> None:
        if not self.enabled or self._workers:
            return
        n = max(1, int(app_config.DASHBOARD_AGENTIC_MAX_CONCURRENCY))
        for idx in range(n):
            self._workers.append(asyncio.create_task(self._worker(idx)))

    async def stop(self) -> None:
        for t in self._workers:
            t.cancel()
        for t in self._workers:
            try:
                await t
            except Exception:
                pass
        self._workers.clear()

    async def enqueue_from_report(
        self,
        report: dict,
        *,
        namespace: str | None,
        app_filter: str,
        probe: bool | None,
    ) -> None:
        if not self.enabled or not app_config.DASHBOARD_AGENTIC_AUTO_ENQUEUE:
            return
        scan_id = self._scan_id(report, namespace=namespace, app_filter=app_filter, probe=probe)
        apps = report.get("apps") or []
        shared = self._build_shared_snapshot(report)
        async with self._lock:
            self._shared_by_scan[scan_id] = shared
            for app in apps:
                status = str(app.get("overall_status") or "")
                if app_config.DASHBOARD_AGENTIC_ONLY_FAILED and not _is_failed(status):
                    continue
                key = self._job_key(scan_id, str(app.get("namespace") or ""), str(app.get("app") or ""))
                if key in self._jobs and self._jobs[key].status in {"queued", "running", "complete"}:
                    continue
                self._jobs[key] = _Job(
                    key=key,
                    scan_id=scan_id,
                    namespace=str(app.get("namespace") or ""),
                    app=str(app.get("app") or ""),
                    overall_status=status,
                    app_payload=app,
                    shared_evidence=shared,
                )
                self._latest_by_app[self._app_key(self._jobs[key].namespace, self._jobs[key].app)] = key
                self._created_at_mono[key] = time.monotonic()
                self._metrics["queued"] += 1
                self._persist_job(self._jobs[key])
                await self._queue.put(key)
            self._prune_stale()

    async def enqueue_app(
        self,
        report: dict,
        *,
        namespace: str | None,
        app_filter: str,
        probe: bool | None,
        app_name: str,
    ) -> bool:
        if not self.enabled:
            return False
        scan_id = self._scan_id(report, namespace=namespace, app_filter=app_filter, probe=probe)
        apps = report.get("apps") or []
        shared = self._build_shared_snapshot(report)
        target = next(
            (
                a
                for a in apps
                if str(a.get("app") or "") == app_name
                and (namespace is None or str(a.get("namespace") or "") == namespace)
            ),
            None,
        )
        if not target:
            return False
        status = str(target.get("overall_status") or "")
        if app_config.DASHBOARD_AGENTIC_ONLY_FAILED and not _is_failed(status):
            return False
        key = self._job_key(scan_id, str(target.get("namespace") or ""), str(target.get("app") or ""))
        async with self._lock:
            self._jobs[key] = _Job(
                key=key,
                scan_id=scan_id,
                namespace=str(target.get("namespace") or ""),
                app=str(target.get("app") or ""),
                overall_status=status,
                app_payload=target,
                shared_evidence=shared,
            )
            self._latest_by_app[self._app_key(self._jobs[key].namespace, self._jobs[key].app)] = key
            self._created_at_mono[key] = time.monotonic()
            self._metrics["queued"] += 1
            self._persist_job(self._jobs[key])
            await self._queue.put(key)
        return True

    async def apply_to_report(
        self,
        report: dict,
        *,
        namespace: str | None,
        app_filter: str,
        probe: bool | None,
    ) -> dict:
        if not self.enabled:
            return report
        scan_id = self._scan_id(report, namespace=namespace, app_filter=app_filter, probe=probe)
        apps = report.get("apps") or []
        async with self._lock:
            for app in apps:
                key = self._job_key(scan_id, str(app.get("namespace") or ""), str(app.get("app") or ""))
                job = self._jobs.get(key)
                if job is None:
                    latest_key = self._latest_by_app.get(
                        self._app_key(str(app.get("namespace") or ""), str(app.get("app") or ""))
                    )
                    if latest_key:
                        job = self._jobs.get(latest_key)
                if not job:
                    continue
                app["agentic_diag"] = AgenticDiagResult(
                    enabled=True,
                    job_id=job.key,
                    status=job.status,  # type: ignore[arg-type]
                    scan_id=job.scan_id,
                    mcp_calls_used=job.mcp_calls_used,
                    mcp_calls_budget=max(1, int(app_config.DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS)),
                    retries_used=job.retries_used,
                    retries_budget=max(0, int(app_config.DASHBOARD_AGENTIC_APP_MAX_RETRIES)),
                    elapsed_sec=self._elapsed_sec(job),
                    current_step=job.current_step,
                    started_at=job.started_at,
                    finished_at=job.finished_at,
                    error=job.error,
                    steps=job.steps or [],
                    approval=job.approval,
                    findings=job.findings or [],
                    remediation_plan=job.remediation_plan,
                ).model_dump()
        return report

    async def _worker(self, _idx: int) -> None:
        while True:
            key = await self._queue.get()
            try:
                await self._run_one(key)
            finally:
                self._queue.task_done()

    async def _run_one(self, key: str) -> None:
        async with self._lock:
            job = self._jobs.get(key)
            if not job or job.status in {"complete", "cancelled", "needs_approval"}:
                return
            job.status = "running"
            job.started_at = _now_iso()
            job.current_step = "starting"
            self._metrics["running"] += 1
            self._persist_job(job)
        timeout = max(1, int(app_config.DASHBOARD_AGENTIC_APP_MAX_TIME_SEC))
        max_retries = max(0, int(app_config.DASHBOARD_AGENTIC_APP_MAX_RETRIES))
        try:
            findings = []
            attempts = 0
            while True:
                try:
                    findings = await asyncio.wait_for(
                        self._simulate_diag(job),
                        timeout=timeout,
                    )
                    break
                except Exception:
                    if attempts >= max_retries:
                        raise
                    attempts += 1
                    async with self._lock:
                        if key in self._jobs:
                            self._jobs[key].retries_used = attempts
            async with self._lock:
                if key in self._jobs:
                    # Preserve needs_approval set inside the simulate loop.
                    if self._jobs[key].status == "needs_approval":
                        self._persist_job(self._jobs[key])
                    else:
                        stored = self._jobs[key]
                        stored.status = "complete"
                        stored.findings = findings
                        stored.finished_at = _now_iso()
                        if stored.remediation_plan:
                            stored.current_step = "remediation plan ready"
                        else:
                            stored.current_step = "done"
                        self._metrics["complete"] += 1
                        self._persist_job(stored)
        except asyncio.TimeoutError:
            async with self._lock:
                if key in self._jobs:
                    self._jobs[key].status = "timeout"
                    self._jobs[key].error = "budget timeout"
                    self._jobs[key].finished_at = _now_iso()
                    self._jobs[key].current_step = "timeout"
                    self._metrics["timeout"] += 1
                    self._persist_job(self._jobs[key])
        except Exception as exc:
            async with self._lock:
                if key in self._jobs:
                    job = self._jobs[key]
                    job.status = "error"
                    job.error = str(exc)
                    job.finished_at = _now_iso()
                    job.current_step = "error"
                    # AD14: on budget/error, still surface deterministic operator actions.
                    if not job.findings:
                        job.findings = self._deterministic_action_findings(job)
                    self._metrics["error"] += 1
                    self._persist_job(job)

    async def _simulate_diag(self, job: _Job) -> list[dict]:
        await asyncio.sleep(0.01)
        payload = job.app_payload or {}
        findings: list[dict] = []

        used = 0

        def _use(tool: str) -> None:
            nonlocal used
            ensure_allowed(tool)
            ensure_budget(used)
            used += 1

        steps: list[dict] = []

        async def _step(title: str, detail: str, tool: str | None = None, status: str = "done") -> None:
            steps.append(
                AgenticStep(
                    index=len(steps) + 1,
                    title=title,
                    detail=detail,
                    tool=tool,
                    status=status,  # type: ignore[arg-type]
                ).model_dump()
            )
            job.current_step = title
            job.steps = list(steps)
            job.mcp_calls_used = used
            # AD13: publish partial progress so UI can poll live steps.
            if job.key in self._jobs:
                stored = self._jobs[job.key]
                if stored.status not in {"needs_approval", "complete", "error", "timeout", "cancelled"}:
                    stored.status = "running"
                stored.steps = list(steps)
                stored.current_step = title
                stored.mcp_calls_used = used
                self._persist_job(stored)
            await asyncio.sleep(0)

        # RP1–RP3: remediation playbooks — skip simulated tool accounting when
        # live MCP reads are on (real calls happen inside the plan runner).
        remediation_on = bool(
            getattr(app_config, "DASHBOARD_AGENTIC_REMEDIATION_PLAN", False)
        )
        live_mcp = remediation_on and bool(
            getattr(app_config, "DASHBOARD_AGENTIC_LIVE_MCP_READS", False)
        )
        if remediation_on and live_mcp:
            evidence = self._evidence_from_payload(payload, job)
            await _step(
                "Built evidence pack",
                "Packed diagnosis + hops; starting live MCP reads for playbook steps.",
                None,
            )
            return await self._complete_with_remediation_plan(
                job,
                evidence=evidence,
                steps=steps,
                used=used,
                step_fn=_step,
                live_mcp=True,
            )

        _use("pods_list")
        await _step("Checked pods status", "Loaded app pods and health states.", "pods_list")
        _use("events_list")
        await _step("Checked warning events", "Correlated recent Warning events for this app.", "events_list")
        _use("resources_list")
        await _step("Checked shared namespace signals", "Compared app failure with namespace-wide platform context.", "resources_list")
        _use("pods_log")
        await _step("Checked recent pod logs", "Extracted startup symptoms from recent log lines.", "pods_log")

        evidence = self._evidence_from_payload(payload, job)
        await _step(
            "Built evidence pack",
            "Packed diagnosis, hops, startup triage, rollout, and operator actions for reasoning.",
            None,
        )

        # RP1/RP2: multi-step remediation playbook without live MCP.
        if remediation_on:
            return await self._complete_with_remediation_plan(
                job,
                evidence=evidence,
                steps=steps,
                used=used,
                step_fn=_step,
                live_mcp=False,
            )

        # AD12: deterministic sufficiency gate — clear fixes skip LLM synthesis.
        gate = assess_sufficiency(evidence)
        if gate and gate.get("sufficient") and str(gate.get("command") or "").strip():
            root = str(gate.get("root_cause") or "known")
            findings = [
                AgenticFinding(
                    title=f"Likely cause: {root}",
                    confidence=0.88,
                    summary=str(gate.get("rationale") or ""),
                    evidence=[
                        AgenticEvidence(
                            source=str(gate.get("source") or "sufficiency_gate"),
                            detail="Deterministic engine/triage/rollout evidence is sufficient.",
                        )
                    ],
                    suggestion=str(gate.get("command")),
                ).model_dump()
            ]
            if job.shared_evidence:
                findings.append(
                    AgenticFinding(
                        title="Namespace shared evidence context",
                        confidence=0.62,
                        summary=(
                            f"{job.shared_evidence.get('failed_apps', 0)} failed app(s), "
                            f"{job.shared_evidence.get('namespace_count', 0)} namespace summary row(s)"
                        ),
                        evidence=[
                            AgenticEvidence(
                                source="shared_snapshot",
                                detail=f"network policies={job.shared_evidence.get('network_policy_total', 0)}",
                            )
                        ],
                        suggestion="Correlate app failure with namespace-level pressure and policy signals.",
                    ).model_dump()
                )
            await self._enter_needs_approval(
                job,
                steps=steps,
                used=used,
                findings=findings,
                command=str(gate["command"]),
                reason=str(gate.get("rationale") or "Deterministic sufficiency gate."),
                risk=str(gate.get("risk") or "write"),
                detail_prefix="Based on deterministic evidence pack",
            )
            return []

        reason_step_idx = len(steps) + 1
        await _step("LLM reasoning", "Agent reasoning over collected read-only evidence.", None)
        llm1 = reason_over_evidence(evidence)
        findings.extend(self._findings_from_reason(llm1, source="llm"))
        if job.shared_evidence:
            findings.append(
                AgenticFinding(
                    title="Namespace shared evidence context",
                    confidence=0.62,
                    summary=(
                        f"{job.shared_evidence.get('failed_apps', 0)} failed app(s), "
                        f"{job.shared_evidence.get('namespace_count', 0)} namespace summary row(s)"
                    ),
                    evidence=[
                        AgenticEvidence(
                            source="shared_snapshot",
                            detail=f"network policies={job.shared_evidence.get('network_policy_total', 0)}",
                        )
                    ],
                    suggestion="Correlate app failure with namespace-level pressure and policy signals.",
                ).model_dump()
            )

        # P3: bounded replan loop when LLM needs more read evidence.
        already_used = {"pods_list", "events_list", "resources_list", "pods_log"}
        if llm1.get("next_intent") == "needs_more_evidence":
            targeted = select_targeted_reads(
                [str(t) for t in (llm1.get("next_reads") or [])],
                already_used=already_used,
                gaps=list(evidence.get("gaps") or []),
                limit=2,
            )
            for tool in targeted:
                if tool not in READONLY_ALLOWLIST:
                    continue
                _use(tool)
                already_used.add(tool)
                await _step(
                    f"Additional read check ({tool})",
                    f"Based on Step {reason_step_idx}, agent requested more read evidence via {tool}.",
                    tool,
                )
                evidence["additional_reads"] = (evidence.get("additional_reads") or []) + [tool]
            await _step(
                "LLM replan",
                f"Based on Step {reason_step_idx} and additional reads, agent replanned diagnosis.",
                None,
            )
            llm2 = reason_over_evidence(evidence | {"prior_reasoning": llm1})
            findings = self._findings_from_reason(llm2, source="llm_replan")
            if job.shared_evidence:
                findings.append(
                    AgenticFinding(
                        title="Namespace shared evidence context",
                        confidence=0.62,
                        summary=(
                            f"{job.shared_evidence.get('failed_apps', 0)} failed app(s), "
                            f"{job.shared_evidence.get('namespace_count', 0)} namespace summary row(s)"
                        ),
                        evidence=[
                            AgenticEvidence(
                                source="shared_snapshot",
                                detail=f"network policies={job.shared_evidence.get('network_policy_total', 0)}",
                            )
                        ],
                        suggestion="Correlate app failure with namespace-level pressure and policy signals.",
                    ).model_dump()
                )
            llm1 = llm2

        # AD14: upgrade advisory-only LLM results when deterministic pack is clear.
        llm1 = upgrade_llm_if_advisory(evidence, llm1)
        if llm1.get("next_intent") == "non_read_action" and findings:
            findings = self._findings_from_reason(llm1, source="llm_upgraded") + findings[1:]

        # P4 approval gate: all non-read proposals require human approval.
        if llm1.get("next_intent") == "non_read_action" and str(llm1.get("proposed_command") or "").strip():
            await self._enter_needs_approval(
                job,
                steps=steps,
                used=used,
                findings=findings,
                command=str(llm1.get("proposed_command")),
                reason=str(llm1.get("rationale") or llm1.get("summary") or "Non-read action requested by LLM."),
                risk=str(llm1.get("proposed_risk") or "sensitive"),
                detail_prefix="Based on LLM reasoning",
            )
            return []

        # Budget/complete path: prefer deterministic operator actions as suggestions.
        actions = ((evidence.get("diagnosis") or {}).get("operator_actions") or [])
        if actions and not any((f.get("suggestion") or "") for f in findings):
            act = actions[0]
            findings.append(
                AgenticFinding(
                    title=f"Engine action: {act.get('action') or 'next step'}",
                    confidence=float((evidence.get("diagnosis") or {}).get("confidence") or 0.7),
                    summary=str(act.get("reason") or act.get("action") or ""),
                    evidence=[AgenticEvidence(source="diagnosis.operator_actions", detail=str(act.get("command") or ""))],
                    suggestion=str(act.get("command") or "") or None,
                ).model_dump()
            )

        job.steps = steps
        job.mcp_calls_used = used
        async with self._lock:
            if job.key in self._jobs:
                self._jobs[job.key].mcp_calls_used = used
                self._metrics["mcp_calls_total"] += used
                self._jobs[job.key].steps = steps
        return findings[:3]

    async def _complete_with_remediation_plan(
        self,
        job: _Job,
        *,
        evidence: dict,
        steps: list[dict],
        used: int,
        step_fn,
        live_mcp: bool = False,
        call_tool=None,
    ) -> list[dict]:
        """Attach a full troubleshooting plan; gate only mutate (scale/delete)."""
        plan = build_remediation_plan(evidence)
        await step_fn(
            "Built remediation plan",
            f"Playbook for root_cause={plan.root_cause} with {len(plan.steps)} steps.",
            None,
        )

        if live_mcp:
            await step_fn(
                "Live MCP investigation",
                "Running read-only MCP calls for playbook read/verify steps.",
                None,
            )

            async def _progress(updated_plan, used_now: int) -> None:
                nonlocal used
                used = used_now
                job.mcp_calls_used = used
                job.remediation_plan = updated_plan.model_dump()
                job.current_step = "live MCP reads"
                if job.key in self._jobs:
                    stored = self._jobs[job.key]
                    stored.mcp_calls_used = used
                    stored.remediation_plan = job.remediation_plan
                    stored.current_step = job.current_step
                    if stored.status not in {
                        "needs_approval",
                        "complete",
                        "error",
                        "timeout",
                        "cancelled",
                    }:
                        stored.status = "running"
                    self._persist_job(stored)

            plan, used = await run_live_reads(
                plan,
                namespace=job.namespace,
                app=job.app,
                used_calls=used,
                call_tool=call_tool,
                on_progress=_progress,
            )
            await step_fn(
                "MCP reads complete",
                f"Filled playbook results with {used} MCP call(s).",
                None,
            )

        mutate = first_mutate_step(plan)
        done_reads = sum(
            1 for s in plan.steps if s.kind in {"read", "verify"} and s.status == "done"
        )
        findings = [
            AgenticFinding(
                title=f"Troubleshooting plan: {plan.root_cause}",
                confidence=float(plan.confidence or 0.8),
                summary=plan.summary
                or f"{len(plan.steps)} ordered steps for {job.app}.",
                evidence=[
                    AgenticEvidence(
                        source="remediation_playbook",
                        detail=(
                            f"{len(plan.steps)} steps; "
                            f"live_mcp={'yes' if live_mcp else 'no'}; "
                            f"reads_done={done_reads}; "
                            f"mutate_gated={'yes' if mutate else 'no'}"
                        ),
                    )
                ],
                suggestion=(mutate.command if mutate else plan.steps[0].command if plan.steps else None),
            ).model_dump()
        ]

        approval = None
        if mutate and mutate.command:
            risk = "delete" if "delete" in mutate.command else "write"
            approval = AgenticApprovalRequest(
                request_id=f"apr-{int(time.time() * 1000)}",
                command=mutate.command,
                reason=mutate.why or mutate.title,
                risk=risk,  # type: ignore[arg-type]
                impact_hint=f"Mutate step {mutate.id}: {mutate.title}",
                status="pending",
                step_id=mutate.id,
            ).model_dump()
            # Mark mutate step blocked pending approval.
            plan_steps = []
            for s in plan.steps:
                data = s.model_dump()
                if s.id == mutate.id:
                    data["status"] = "blocked"
                plan_steps.append(data)
            plan_dict = plan.model_dump()
            plan_dict["steps"] = plan_steps
        else:
            plan_dict = plan.model_dump()

        job.remediation_plan = plan_dict
        job.approval = approval
        job.findings = findings
        job.steps = steps
        job.mcp_calls_used = used
        job.current_step = "remediation plan ready"
        # Stay off needs_approval so the full plan is the primary UX; Approve
        # is shown for the mutate step while status can be complete.
        async with self._lock:
            if job.key in self._jobs:
                stored = self._jobs[job.key]
                stored.remediation_plan = plan_dict
                stored.approval = approval
                stored.findings = findings
                stored.steps = steps
                stored.mcp_calls_used = used
                stored.current_step = job.current_step
                self._metrics["mcp_calls_total"] += used
                self._persist_job(stored)
        return findings

    async def _enter_needs_approval(
        self,
        job: _Job,
        *,
        steps: list[dict],
        used: int,
        findings: list[dict],
        command: str,
        reason: str,
        risk: str,
        detail_prefix: str,
    ) -> None:
        req_id = f"apr-{int(time.time() * 1000)}"
        approval = AgenticApprovalRequest(
            request_id=req_id,
            command=command,
            reason=reason,
            risk=risk if risk in {"write", "delete", "sensitive"} else "sensitive",  # type: ignore[arg-type]
            impact_hint=f"May change cluster state for {job.app} in {job.namespace}.",
            status="pending",
        ).model_dump()
        steps.append(
            AgenticStep(
                index=len(steps) + 1,
                title="Awaiting human approval",
                detail=f"{detail_prefix}, non-read command requires approval: {command}",
                status="blocked",
            ).model_dump()
        )
        job.status = "needs_approval"
        job.approval = approval
        job.steps = steps
        job.current_step = "awaiting human approval"
        job.mcp_calls_used = used
        job.findings = findings[:3]
        async with self._lock:
            if job.key in self._jobs:
                stored = self._jobs[job.key]
                stored.status = job.status
                stored.approval = job.approval
                stored.steps = job.steps
                stored.current_step = job.current_step
                stored.mcp_calls_used = job.mcp_calls_used
                stored.findings = job.findings
                self._metrics["mcp_calls_total"] += used
                self._persist_job(stored)

    def _evidence_from_payload(self, payload: dict, job: _Job) -> dict:
        # Prefer the full card payload; ensure identity fields are present.
        base = dict(payload or {})
        base.setdefault("app", job.app)
        base.setdefault("namespace", job.namespace)
        base.setdefault("overall_status", job.overall_status)
        return build_evidence_pack(base, shared=job.shared_evidence or {})

    def _findings_from_reason(self, reason: dict, *, source: str) -> list[dict]:
        root = str(reason.get("root_cause") or "unknown")
        conf = float(reason.get("confidence") or 0.6)
        summary = str(reason.get("summary") or "No summary available.")
        rationale = str(reason.get("rationale") or "")
        suggestion = str(reason.get("proposed_command") or "") or None
        return [
            AgenticFinding(
                title=f"Likely cause: {root}",
                confidence=conf,
                summary=summary,
                evidence=[AgenticEvidence(source=source, detail=rationale or summary)],
                suggestion=suggestion,
            ).model_dump()
        ]

    def _deterministic_action_findings(self, job: _Job) -> list[dict]:
        payload = job.app_payload or {}
        diag = payload.get("diagnosis") or {}
        actions = diag.get("operator_actions") or []
        if not actions:
            return []
        act = actions[0]
        return [
            AgenticFinding(
                title=f"Engine action: {act.get('action') or 'next step'}",
                confidence=float(diag.get("confidence") or 0.7),
                summary=str(act.get("reason") or "Deterministic fallback after agent budget/error."),
                evidence=[AgenticEvidence(source="diagnosis.operator_actions", detail=str(act.get("command") or ""))],
                suggestion=str(act.get("command") or "") or None,
            ).model_dump()
        ]

    def _scan_id(
        self,
        report: dict,
        *,
        namespace: str | None,
        app_filter: str,
        probe: bool | None,
    ) -> str:
        gen = str(report.get("generated_at") or "unknown")
        return f"{namespace or ''}|{app_filter}|{probe}|{gen}"

    def _job_key(self, scan_id: str, namespace: str, app: str) -> str:
        return f"{scan_id}|{namespace}|{app}"

    def _app_key(self, namespace: str, app: str) -> str:
        return f"{namespace}|{app}"

    def _build_shared_snapshot(self, report: dict) -> dict:
        apps = report.get("apps") or []
        ns = report.get("namespace_platform") or []
        return {
            "failed_apps": len(
                [a for a in apps if str(a.get("overall_status") or "") in {"fail", "warn"}]
            ),
            "namespace_count": len(ns),
            "network_policy_total": sum(int(s.get("network_policy_count") or 0) for s in ns),
        }

    def _persist_job(self, job: _Job) -> None:
        self._redis.write_job(
            job.key,
            {
                "scan_id": job.scan_id,
                "namespace": job.namespace,
                "app": job.app,
                "status": job.status,
                "retries_used": job.retries_used,
                "mcp_calls_used": job.mcp_calls_used,
                "started_at": job.started_at,
                "finished_at": job.finished_at,
                "error": job.error,
                "findings": job.findings or [],
                "approval": job.approval,
                "remediation_plan": job.remediation_plan,
                "current_step": job.current_step,
                "steps": job.steps or [],
            },
        )

    def _update_plan_mutate_status(
        self, job: _Job, *, approved: bool, note: str
    ) -> None:
        plan = job.remediation_plan
        if not isinstance(plan, dict):
            return
        step_id = (job.approval or {}).get("step_id")
        steps_out = []
        for s in plan.get("steps") or []:
            row = dict(s)
            if step_id and str(row.get("id")) == str(step_id):
                row["status"] = "done" if approved else "skipped"
                row["result"] = note
            steps_out.append(row)
        job.remediation_plan = {**plan, "steps": steps_out}

    def metrics(self) -> dict:
        return {
            **self._metrics,
            "queue_depth": self._queue.qsize(),
            "jobs_tracked": len(self._jobs),
            "redis_active": self._redis.active,
        }

    async def apply_approval(self, job_id: str, decision: str) -> bool:
        async with self._lock:
            job = self._jobs.get(job_id)
            if not job or not job.approval:
                return False
            if job.approval.get("status") != "pending":
                return False
            # Legacy sufficiency gate uses needs_approval; RP2 keeps complete + pending mutate.
            if job.status not in {"needs_approval", "complete"}:
                return False
            approved = decision == "approve"
            job.approval["status"] = "approved" if approved else "rejected"
            self._append_audit(job, decision)
            has_plan = bool(job.remediation_plan)
            if approved:
                cmd = str((job.approval or {}).get("command") or "")
                execute_on = bool(
                    getattr(app_config, "DASHBOARD_AGENTIC_EXECUTE_APPROVED", False)
                )
                exec_result: dict | None = None
                if execute_on:
                    from app.agentic_diag.execute import execute_approved_command

                    exec_result = execute_approved_command(
                        command=cmd,
                        namespace=job.namespace,
                    )
                    job.approval["execute_result"] = exec_result
                job.status = "complete"
                if execute_on and exec_result and exec_result.get("executed"):
                    job.current_step = "approved command executed"
                    suggestion = (
                        f"Executed: {cmd}. Re-scan the app to verify recovery."
                    )
                    summary = f"Executed approved command: {cmd}"
                    detail = "Operator approved; allowlisted mutation ran against the cluster."
                    note = "Approved and executed."
                elif execute_on and exec_result and not exec_result.get("executed"):
                    job.current_step = "approved but not executed"
                    err = exec_result.get("error") or "execution failed"
                    suggestion = f"Not executed — {err}. Copy and run manually: {cmd}"
                    summary = f"Approved but not executed: {cmd}"
                    detail = f"Execution skipped/failed: {err}"
                    note = f"Approved but not executed: {err}"
                else:
                    job.current_step = "approved — not executed (copy/run)"
                    suggestion = (
                        f"Not executed — copy/run manually (DASHBOARD_AGENTIC_EXECUTE_APPROVED=false): {cmd}"
                    )
                    summary = f"Approved (handoff only): {cmd}"
                    detail = "Approve is audit-only; command was not executed on the cluster."
                    note = "Approved (copy/run handoff)."
                if has_plan:
                    self._update_plan_mutate_status(job, approved=True, note=note)
                    # Keep the troubleshooting plan as the primary finding; append approval note.
                    prior = list(job.findings or [])
                    prior.append(
                        AgenticFinding(
                            title="Mutate step approved",
                            confidence=0.7,
                            summary=summary,
                            evidence=[AgenticEvidence(source="approval", detail=detail)],
                            suggestion=suggestion,
                        ).model_dump()
                    )
                    job.findings = prior[:4]
                else:
                    job.findings = [
                        AgenticFinding(
                            title="Human approved sensitive follow-up",
                            confidence=0.7,
                            summary=summary,
                            evidence=[AgenticEvidence(source="approval", detail=detail)],
                            suggestion=suggestion,
                        ).model_dump()
                    ]
            elif has_plan:
                self._update_plan_mutate_status(
                    job,
                    approved=False,
                    note="Operator rejected mutate step; continue with advisory/verify only.",
                )
                job.status = "complete"
                job.current_step = "mutate rejected — plan remains for reads"
                prior = list(job.findings or [])
                prior.append(
                    AgenticFinding(
                        title="Mutate step rejected",
                        confidence=0.6,
                        summary="Operator rejected delete/scale; follow read/verify/advisory steps only.",
                        evidence=[
                            AgenticEvidence(
                                source="approval",
                                detail="Rejected mutate; remediation plan still available.",
                            )
                        ],
                        suggestion=None,
                    ).model_dump()
                )
                job.findings = prior[:4]
            else:
                # P5: reject path must replan using read-only evidence.
                ev = self._evidence_from_payload(job.app_payload or {}, job)
                steps = list(job.steps or [])
                prior_idx = len(steps)
                steps.append(
                    AgenticStep(
                        index=prior_idx + 1,
                        title="Rejected non-read command",
                        detail="Operator rejected sensitive command; switching to read-only replan.",
                        status="done",
                    ).model_dump()
                )
                # Optional additional read when reject path is thin on evidence.
                if not (ev.get("failing_hops") or (ev.get("startup_triage") or {}).get("findings")):
                    try:
                        ensure_allowed("events_list")
                        ensure_budget(job.mcp_calls_used)
                        job.mcp_calls_used += 1
                        steps.append(
                            AgenticStep(
                                index=len(steps) + 1,
                                title="Additional read check (events_list)",
                                detail=f"Based on Step {prior_idx + 1}, collecting more Warning events.",
                                tool="events_list",
                                status="done",
                            ).model_dump()
                        )
                        ev["additional_reads"] = ["events_list"]
                    except Exception:
                        pass
                replanned = reason_over_evidence(
                    ev
                    | {
                        "rejection": {
                            "command": (job.approval or {}).get("command"),
                            "reason": "operator rejected non-read command",
                        }
                    }
                )
                steps.append(
                    AgenticStep(
                        index=len(steps) + 1,
                        title="LLM replan after reject",
                        detail="Based on rejection and available read evidence, agent produced an alternate path.",
                        status="done",
                    ).model_dump()
                )
                job.steps = steps
                job.status = "complete"
                job.current_step = "rejected command; replanned with read-only evidence"
                job.findings = self._findings_from_reason(replanned, source="llm_replan_after_reject")
            job.finished_at = _now_iso()
            self._persist_job(job)
        return True

    def _prune_stale(self) -> None:
        ttl = max(30, int(app_config.DASHBOARD_AGENTIC_QUEUE_TTL_SEC))
        now = time.monotonic()
        stale = [k for k, ts in self._created_at_mono.items() if (now - ts) > ttl]
        for k in stale:
            job = self._jobs.get(k)
            if job is not None:
                app_key = self._app_key(job.namespace, job.app)
                if self._latest_by_app.get(app_key) == k:
                    self._latest_by_app.pop(app_key, None)
            self._created_at_mono.pop(k, None)
            self._jobs.pop(k, None)

    def _elapsed_sec(self, job: _Job) -> int | None:
        if not job.started_at:
            return None
        start = self._created_at_mono.get(job.key)
        if start is None:
            return None
        return max(0, int(time.monotonic() - start))

    def _append_audit(self, job: _Job, decision: str) -> None:
        path = Path(app_config.DASHBOARD_AGENTIC_AUDIT_LOG_PATH)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except Exception:
            return
        findings = job.findings or []
        root_cause = None
        if findings:
            title = str((findings[0] or {}).get("title") or "")
            if title.startswith("Likely cause: "):
                root_cause = title.replace("Likely cause: ", "", 1)
            else:
                root_cause = title or None
        evidence_blob = json.dumps(
            {
                "app": job.app,
                "namespace": job.namespace,
                "command": (job.approval or {}).get("command"),
                "findings": findings[:2],
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        rec = {
            "ts": _now_iso(),
            "job_id": job.key,
            "scan_id": job.scan_id,
            "namespace": job.namespace,
            "app": job.app,
            "root_cause": root_cause,
            "decision": decision,
            "command": (job.approval or {}).get("command"),
            "reason": (job.approval or {}).get("reason"),
            "risk": (job.approval or {}).get("risk"),
            "evidence_hash": hashlib.sha256(evidence_blob.encode("utf-8")).hexdigest()[:16],
        }
        try:
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
        except Exception:
            return

    def read_audits(self, limit: int = 100) -> list[dict]:
        path = Path(app_config.DASHBOARD_AGENTIC_AUDIT_LOG_PATH)
        if not path.exists():
            return []
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except Exception:
            return []
        out: list[dict] = []
        for line in reversed(lines[-max(1, limit) :]):
            try:
                out.append(json.loads(line))
            except Exception:
                continue
        return out


agentic_diag_manager = AgenticDiagManager()

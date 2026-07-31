"""Agentic deep-diagnosis schemas for dashboard app cards."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

AgenticJobStatus = Literal[
    "queued",
    "running",
    "needs_approval",
    "complete",
    "error",
    "timeout",
    "cancelled",
]

RemediationStepKind = Literal["read", "verify", "mutate", "advisory"]
RemediationStepStatus = Literal[
    "suggested",
    "running",
    "done",
    "blocked",
    "skipped",
]


class AgenticEvidence(BaseModel):
    source: str
    detail: str


class AgenticFinding(BaseModel):
    title: str
    confidence: float = 0.0
    summary: str
    evidence: list[AgenticEvidence] = Field(default_factory=list)
    suggestion: str | None = None


class AgenticStep(BaseModel):
    index: int
    title: str
    detail: str
    tool: str | None = None
    status: Literal["done", "running", "pending", "blocked"] = "done"


class AgenticApprovalRequest(BaseModel):
    request_id: str
    command: str
    reason: str
    risk: Literal["write", "delete", "sensitive"] = "sensitive"
    impact_hint: str | None = None
    status: Literal["pending", "approved", "rejected"] = "pending"
    step_id: str | None = None


class RemediationStep(BaseModel):
    id: str
    kind: RemediationStepKind = "read"
    title: str
    why: str = ""
    command: str | None = None
    expected: str | None = None
    requires_approval: bool = False
    status: RemediationStepStatus = "suggested"
    result: str | None = None


class RemediationPlan(BaseModel):
    root_cause: str
    summary: str = ""
    confidence: float = 0.0
    steps: list[RemediationStep] = Field(default_factory=list)


class AgenticDiagResult(BaseModel):
    enabled: bool = False
    job_id: str | None = None
    status: AgenticJobStatus | None = None
    scan_id: str | None = None
    mcp_calls_used: int = 0
    mcp_calls_budget: int = 0
    retries_used: int = 0
    retries_budget: int = 0
    elapsed_sec: int | None = None
    current_step: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
    steps: list[AgenticStep] = Field(default_factory=list)
    approval: AgenticApprovalRequest | None = None
    findings: list[AgenticFinding] = Field(default_factory=list)
    remediation_plan: RemediationPlan | None = None

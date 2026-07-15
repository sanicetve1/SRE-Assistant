"""Health dashboard report schemas (Platform Phase 12)."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

CheckStatus = Literal["pass", "warn", "fail", "no_access", "unavailable"]


class HealthCheck(BaseModel):
    id: str
    category: Literal["platform", "namespace"]
    status: CheckStatus
    summary: str
    details: str | None = None
    namespace: str | None = None


class HealthSummary(BaseModel):
    pass_count: int = 0
    warn_count: int = 0
    fail_count: int = 0
    no_access_count: int = 0
    unavailable_count: int = 0


class HealthReport(BaseModel):
    generated_at: str
    connection_mode: str
    cluster_version: str | None = None
    checks: list[HealthCheck] = Field(default_factory=list)
    summary: HealthSummary = Field(default_factory=HealthSummary)


class ConnectionStatus(BaseModel):
    mode: str
    reachable: bool
    cluster_version: str | None = None
    message: str
    watch_namespaces: list[str] = Field(default_factory=list)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def summarize_checks(checks: list[HealthCheck]) -> HealthSummary:
    summary = HealthSummary()
    for check in checks:
        if check.status == "pass":
            summary.pass_count += 1
        elif check.status == "warn":
            summary.warn_count += 1
        elif check.status == "fail":
            summary.fail_count += 1
        elif check.status == "no_access":
            summary.no_access_count += 1
        elif check.status == "unavailable":
            summary.unavailable_count += 1
    return summary

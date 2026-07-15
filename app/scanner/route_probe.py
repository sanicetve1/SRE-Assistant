"""Phase 14 — optional HTTP probes against OpenShift route hosts."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from app.schemas.apps import AppFlowHop, HopStatus

logger = logging.getLogger(__name__)


@dataclass
class RouteProbeResult:
    samples: int = 0
    ok: int = 0
    status_counts: dict[int, int] = field(default_factory=dict)
    errors: int = 0

    def hop(self) -> AppFlowHop:
        detail = _format_detail(self)
        status = _status_for_result(self)
        return AppFlowHop(id="traffic", label="Route traffic", status=status, detail=detail)


class RouteProber(Protocol):
    def probe(self, host: str) -> RouteProbeResult: ...


class HttpxRouteProber:
    def __init__(
        self,
        *,
        samples: int = 5,
        timeout_sec: float = 5.0,
        verify_ssl: bool = False,
    ) -> None:
        self._samples = max(1, samples)
        self._timeout = timeout_sec
        self._verify_ssl = verify_ssl

    def probe(self, host: str) -> RouteProbeResult:
        url = f"https://{host}/"
        result = RouteProbeResult(samples=self._samples)
        try:
            with httpx.Client(verify=self._verify_ssl, timeout=self._timeout) as client:
                for _ in range(self._samples):
                    try:
                        response = client.get(url, follow_redirects=True)
                        code = response.status_code
                        result.status_counts[code] = result.status_counts.get(code, 0) + 1
                        if 200 <= code < 300:
                            result.ok += 1
                    except httpx.TimeoutException:
                        result.errors += 1
                    except httpx.HTTPError as exc:
                        logger.debug("route probe HTTP error for %s: %s", host, exc)
                        result.errors += 1
        except Exception as exc:
            logger.warning("route probe failed for %s: %s", host, exc)
            result.errors = self._samples
        return result


class MockRouteProber:
    """Test double — return a fixed sequence of HTTP status codes per host."""

    def __init__(self, responses: dict[str, list[int]]) -> None:
        self._responses = responses

    def probe(self, host: str) -> RouteProbeResult:
        codes = self._responses.get(host, [])
        result = RouteProbeResult(samples=len(codes) or 1)
        for code in codes:
            result.samples = len(codes)
            if code < 0:
                result.errors += 1
                continue
            result.status_counts[code] = result.status_counts.get(code, 0) + 1
            if 200 <= code < 300:
                result.ok += 1
        return result


def _format_detail(result: RouteProbeResult) -> str:
    total = result.samples
    if total == 0:
        return "no samples"
    if result.errors == total:
        return f"0/{total} OK (unreachable)"
    bad = []
    for code, count in sorted(result.status_counts.items()):
        if code >= 300:
            bad.append(f"{count}× HTTP {code}")
    if bad:
        return f"{result.ok}/{total} OK ({', '.join(bad)})"
    if result.errors:
        return f"{result.ok}/{total} OK ({result.errors} timeout/error)"
    return f"{result.ok}/{total} OK"


def _status_for_result(result: RouteProbeResult) -> HopStatus:
    total = result.samples
    if total == 0 or result.errors == total:
        return "unavailable"
    if result.ok == total:
        return "pass"
    if result.ok == 0:
        return "fail"
    return "warn"

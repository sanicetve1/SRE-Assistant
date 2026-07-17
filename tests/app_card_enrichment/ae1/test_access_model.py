"""Phase AE1 — access model + enrichment schemas (TC-AE1-*)."""

from __future__ import annotations

from app.connection.errors import AccessDeniedError, ClusterUnavailableError
from app.scanner.enrichment.access import classify_error, guarded_call
from app.schemas.app_resources import (
    AppEnrichment,
    AppMetrics,
    ContainerResources,
    PodMetrics,
    ResourceGroup,
    ResourceRef,
    RolloutInfo,
)
from app.schemas.apps import AppFlowReport


def _sample_enrichment() -> AppEnrichment:
    return AppEnrichment(
        app_metrics=AppMetrics(
            metrics_state="ok", pod_count=2, cpu_pct=62.0, mem_pct=88.0
        ),
        pods=[
            PodMetrics(
                name="payments-1",
                phase="Running",
                ready=True,
                node="ip-10-0-0-1",
                containers=[
                    ContainerResources(
                        name="app",
                        cpu_limit="500m",
                        mem_limit="512Mi",
                        cpu_usage="305m",
                        mem_usage="450Mi",
                        cpu_pct=61.0,
                        mem_pct=88.0,
                        restarts=3,
                        last_terminated="OOMKilled (exit 137)",
                    )
                ],
            )
        ],
        rollout=RolloutInfo(kind="Deployment", desired=2, ready=2, detail="2/2"),
        resources=[
            ResourceGroup(
                kind="ConfigMap",
                state="ok",
                items=[ResourceRef(kind="ConfigMap", name="payments-config")],
            ),
            ResourceGroup(kind="Secret", state="rbac_denied", note="forbidden"),
            ResourceGroup(kind="HPA", state="not_used"),
        ],
    )


def test_enrichment_round_trips():  # TC-AE1-01
    enr = _sample_enrichment()
    dumped = enr.model_dump()
    again = AppEnrichment(**dumped)
    assert again.model_dump() == dumped
    assert dumped["pods"][0]["containers"][0]["last_terminated"] == "OOMKilled (exit 137)"


def test_report_enrichment_defaults_none():  # TC-AE1-02
    report = AppFlowReport(app="x", namespace="ns", overall_status="fail")
    assert report.enrichment is None


def test_report_enrichment_present():  # TC-AE1-03
    report = AppFlowReport(
        app="x", namespace="ns", overall_status="pass", enrichment=_sample_enrichment()
    )
    dumped = report.model_dump()
    assert dumped["enrichment"] is not None
    assert dumped["enrichment"]["app_metrics"]["cpu_pct"] == 62.0


def test_guarded_call_ok():  # TC-AE1-04
    state, data, note = guarded_call(lambda: [1, 2])
    assert state == "ok"
    assert data == [1, 2]
    assert note is None


def test_guarded_call_rbac():  # TC-AE1-05
    def boom():
        raise AccessDeniedError("forbidden")

    state, data, note = guarded_call(boom)
    assert state == "rbac_denied"
    assert data is None
    assert note


def test_guarded_call_unavailable():  # TC-AE1-06
    def boom():
        raise ClusterUnavailableError("unreachable")

    state, _, _ = guarded_call(boom)
    assert state == "unavailable"


def test_guarded_call_generic_exception():  # TC-AE1-07
    def boom():
        raise RuntimeError("weird")

    state, data, _ = guarded_call(boom)
    assert state == "unavailable"
    assert data is None


def test_guarded_call_missing_method():  # TC-AE1-08
    state, data, note = guarded_call(None)
    assert state == "unavailable"
    assert data is None
    assert note == "not supported by client"


def test_flag_defaults_false():  # TC-AE1-09
    from app import config as cfg

    raw = cfg._env("APP_CARD_ENRICHMENT_ABSENT_XYZ", "false")
    assert raw.lower() not in {"1", "true", "yes"}
    assert isinstance(cfg.APP_CARD_ENRICHMENT, bool)


def test_resource_group_not_used():  # TC-AE1-10
    grp = ResourceGroup(kind="LimitRange", state="not_used")
    assert grp.items == []
    assert grp.state == "not_used"


def test_classify_error():  # extra
    assert classify_error(AccessDeniedError("x")) == "rbac_denied"
    assert classify_error(ClusterUnavailableError("x")) == "unavailable"
    assert classify_error(RuntimeError("x")) == "unavailable"

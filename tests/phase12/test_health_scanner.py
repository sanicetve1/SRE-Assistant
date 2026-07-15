"""TC-130–TC-136: health scanner and dashboard API."""

import pytest
from fastapi.testclient import TestClient

from app.connection.errors import AccessDeniedError
from app.scanner.health import HealthScanner
from app.web.server import app
from tests.phase12.fake_cluster import (
    FAILING_POD,
    FakeClusterClient,
    HEALTHY_POD,
)


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", ["sanicetve1-dev"])
    monkeypatch.setattr("app.config.CONNECTION_MODE", "external")


def test_scanner_marks_failing_pod_and_warning_events(ocp_env):
    report = HealthScanner(FakeClusterClient()).run()
    by_id = {check.id: check for check in report.checks}

    assert by_id["sanicetve1-dev:pods"].status == "fail"
    assert "test-imagepull" in (by_id["sanicetve1-dev:pods"].details or "")
    assert by_id["sanicetve1-dev:events"].status == "warn"
    assert report.summary.fail_count >= 1


def test_platform_checks_show_no_access_on_sandbox_rbac(ocp_env):
    report = HealthScanner(FakeClusterClient()).run()
    by_id = {check.id: check for check in report.checks}

    assert by_id["cluster_operators"].status == "no_access"
    assert by_id["nodes"].status == "no_access"
    assert by_id["cluster_version"].status == "no_access"


def test_platform_checks_pass_when_rbac_allows(ocp_env):
    client = FakeClusterClient(deny_operators=False, deny_nodes=False, deny_version=False)
    report = HealthScanner(client).run()
    by_id = {check.id: check for check in report.checks}

    assert by_id["cluster_operators"].status == "pass"
    assert by_id["nodes"].status == "pass"
    assert by_id["cluster_version"].status == "pass"


def test_deployment_replica_mismatch_fails(ocp_env):
    deployments = [
        {
            "metadata": {"name": "api", "namespace": "sanicetve1-dev"},
            "spec": {"replicas": 2},
            "status": {"readyReplicas": 1, "availableReplicas": 1},
        }
    ]
    report = HealthScanner(
        FakeClusterClient(deployments=deployments, pods=[HEALTHY_POD])
    ).run()
    dep_check = next(c for c in report.checks if c.id.endswith(":deployments"))
    assert dep_check.status == "fail"


def test_connection_unavailable_when_client_cannot_build(monkeypatch, ocp_env):
    from app.connection.errors import ClusterUnavailableError

    monkeypatch.setattr(
        "app.scanner.health.build_client",
        lambda: (_ for _ in ()).throw(
            ClusterUnavailableError("External mode requires kubeconfig")
        ),
    )
    report = HealthScanner().run()
    assert report.checks[0].status == "unavailable"


def test_health_api_returns_report(monkeypatch, ocp_env):
    monkeypatch.setattr(
        "app.web.server.HealthScanner",
        lambda: HealthScanner(FakeClusterClient()),
    )
    monkeypatch.setattr(
        "app.web.server.validate_connection",
        lambda: type(
            "S",
            (),
            {
                "model_dump": lambda self: {
                    "mode": "external",
                    "reachable": True,
                    "cluster_version": "v1.30.0+fake",
                    "message": "ok",
                    "watch_namespaces": ["sanicetve1-dev"],
                }
            },
        )(),
    )

    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["summary"]["fail_count"] >= 1
    assert any(c["id"] == "sanicetve1-dev:pods" for c in body["checks"])


def test_connection_status_endpoint(monkeypatch, ocp_env):
    monkeypatch.setattr(
        "app.web.server.validate_connection",
        lambda: type(
            "S",
            (),
            {
                "model_dump": lambda self: {
                    "mode": "external",
                    "reachable": False,
                    "cluster_version": None,
                    "message": "External mode requires OCP_API_URL+OCP_TOKEN or a readable kubeconfig",
                    "watch_namespaces": ["sanicetve1-dev"],
                }
            },
        )(),
    )
    client = TestClient(app)
    res = client.get("/api/connection/status")
    assert res.status_code == 200
    assert res.json()["reachable"] is False

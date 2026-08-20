"""RCA detect + ELK investigate loop (no demo data)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.rca import detect, elk_client, engine, store
from app.rca.patterns import load_patterns, match_records


def _pod(*, name, uid, app="pay", restarts=0, reason=None, exit_code=None, generation=1):
    cs = {
        "name": "app",
        "restartCount": restarts,
        "lastState": {},
        "state": {"running": {"startedAt": "2026-08-13T10:00:00Z"}},
    }
    if reason:
        cs["lastState"] = {
            "terminated": {
                "reason": reason,
                "exitCode": exit_code,
                "finishedAt": "2026-08-13T10:03:00Z",
            }
        }
    return {
        "metadata": {
            "name": name,
            "uid": uid,
            "labels": {"app": app},
            "ownerReferences": [{"kind": "ReplicaSet", "name": f"{app}-{generation}abc"}],
        },
        "status": {"phase": "Running", "containerStatuses": [cs]},
    }


def test_restart_with_oom_creates_kube_failure_incident(monkeypatch, tmp_path):
    monkeypatch.setattr("app.config.RCA_DB_PATH", str(tmp_path / "rca.db"))
    ns = "sre-uat"
    first = [_pod(name="pay-a", uid="uid-1", restarts=0)]
    detect.ingest_namespace(ns, first, deployments={"pay": {"metadata": {"generation": 1}}})
    assert store.list_incidents(namespace=ns, app="pay") == []

    second = [_pod(name="pay-a", uid="uid-1", restarts=1, reason="OOMKilled", exit_code=137)]
    created = detect.ingest_namespace(
        ns, second, deployments={"pay": {"metadata": {"generation": 1}}}
    )
    assert len(created) == 1
    assert created[0]["kube_reason"] == "oom_killed"
    assert created[0]["classification"] == "kube_failure"
    assert created[0]["rca_worthy"] == 1


def test_uid_replace_without_term_is_unattributed(monkeypatch, tmp_path):
    monkeypatch.setattr("app.config.RCA_DB_PATH", str(tmp_path / "rca.db"))
    ns = "sre-uat"
    detect.ingest_namespace(ns, [_pod(name="pay-a", uid="uid-old")])
    created = detect.ingest_namespace(ns, [_pod(name="pay-b", uid="uid-new")])
    assert created
    assert created[0]["classification"] == "unattributed_replacement"
    assert created[0]["old_pod"] == "pay-a"
    assert created[0]["new_pod"] == "pay-b"


def test_generation_change_is_expected(monkeypatch, tmp_path):
    monkeypatch.setattr("app.config.RCA_DB_PATH", str(tmp_path / "rca.db"))
    ns = "sre-uat"
    detect.ingest_namespace(
        ns,
        [_pod(name="pay-a", uid="uid-old", generation=1)],
        deployments={"pay": {"metadata": {"generation": 1}}},
    )
    created = detect.ingest_namespace(
        ns,
        [_pod(name="pay-b", uid="uid-new", generation=2)],
        deployments={"pay": {"metadata": {"generation": 2}}},
    )
    assert created
    assert created[0]["classification"] == "expected_change"
    assert created[0]["rca_worthy"] == 0


def test_catalog_matches_oom_line():
    patterns = load_patterns(Path("RCA-engine/catalog/patterns.yaml"))
    matches = match_records(
        patterns,
        [
            {
                "ts": "2026-08-13T10:03:00Z",
                "pod": "pay-a",
                "message": "java.lang.OutOfMemoryError: Java heap space",
            }
        ],
    )
    assert matches[0]["id"] == "java_oom"
    assert matches[0]["evidence"][0]["matched_span"]


def test_index_allowlist_rejects_star(monkeypatch):
    monkeypatch.setattr("app.config.ELK_INDEX_ALLOWLIST", "app-logs-*")
    with pytest.raises(ValueError):
        elk_client.resolve_index("*")
    assert elk_client.resolve_index("app-logs-*") == "app-logs-*"


def test_run_without_elk_is_honest_kube_only(monkeypatch, tmp_path):
    monkeypatch.setattr("app.config.RCA_DB_PATH", str(tmp_path / "rca.db"))
    monkeypatch.setattr("app.config.ELK_URL", "")
    detect.ingest_namespace(ns := "sre-uat", [_pod(name="pay-a", uid="u1")])
    created = detect.ingest_namespace(
        ns, [_pod(name="pay-a", uid="u1", restarts=1, reason="OOMKilled", exit_code=137)]
    )
    report = engine.run_rca(incident_id=created[0]["event_key"])
    assert report["kube_reason"] == "oom_killed"
    assert report["matches"] == []
    assert report["elk"]["error"]
    assert report["conclusion"]["status"] == "inconclusive"
    assert "OutOfMemoryError" not in json.dumps(report["matches"])


def test_run_with_mocked_elk(monkeypatch, tmp_path):
    monkeypatch.setattr("app.config.RCA_DB_PATH", str(tmp_path / "rca.db"))
    monkeypatch.setattr("app.config.ELK_URL", "https://es.example.local")
    monkeypatch.setattr("app.config.ELK_INDEX_ALLOWLIST", "app-logs-*")

    def fake_search(*, index, body, timeout):
        return {
            "hits": {
                "total": {"value": 1},
                "hits": [
                    {
                        "_id": "1",
                        "_source": {
                            "@timestamp": "2026-08-13T10:02:51Z",
                            "message": "java.lang.OutOfMemoryError: Java heap space",
                            "kubernetes": {"namespace": "sre-uat", "pod": {"name": "pay-a"}},
                        },
                    }
                ],
            }
        }

    monkeypatch.setattr("app.rca.elk_client.search", fake_search)
    detect.ingest_namespace("sre-uat", [_pod(name="pay-a", uid="u1")])
    created = detect.ingest_namespace(
        "sre-uat",
        [_pod(name="pay-a", uid="u1", restarts=1, reason="OOMKilled", exit_code=137)],
    )
    report = engine.run_rca(incident_id=created[0]["event_key"])
    assert report["matches"][0]["id"] == "java_oom"
    assert "OutOfMemoryError" in report["matches"][0]["evidence"][0]["message"]
    assert report["conclusion"]["status"] == "supported"


def test_api_run_incident(monkeypatch, tmp_path):
    monkeypatch.setattr("app.config.RCA_DB_PATH", str(tmp_path / "rca.db"))
    monkeypatch.setattr("app.config.ELK_URL", "")
    from fastapi.testclient import TestClient

    from app.web.server import app

    detect.ingest_namespace("sre-uat", [_pod(name="pay-a", uid="u1")])
    created = detect.ingest_namespace(
        "sre-uat",
        [_pod(name="pay-a", uid="u1", restarts=1, reason="OOMKilled", exit_code=137)],
    )
    res = TestClient(app).post("/api/rca/run", json={"incident_id": created[0]["event_key"]})
    assert res.status_code == 200
    body = res.json()
    assert body["kube_reason"] == "oom_killed"
    assert body["matches"] == []
    assert body["elk"]["error"]


def test_api_list_incidents(monkeypatch, tmp_path):
    monkeypatch.setattr("app.config.RCA_DB_PATH", str(tmp_path / "rca.db"))
    from fastapi.testclient import TestClient

    from app.web.server import app

    detect.ingest_namespace("sre-uat", [_pod(name="pay-a", uid="u1")])
    detect.ingest_namespace(
        "sre-uat",
        [_pod(name="pay-a", uid="u1", restarts=1, reason="OOMKilled", exit_code=137)],
    )
    res = TestClient(app).get("/api/rca/incidents?namespace=sre-uat&app=pay")
    assert res.status_code == 200
    body = res.json()
    assert len(body["incidents"]) == 1
    assert body["max_per_app"] == 3


def test_trim_keeps_last_three_rca_incidents(monkeypatch, tmp_path):
    monkeypatch.setattr("app.config.RCA_DB_PATH", str(tmp_path / "rca.db"))
    monkeypatch.setattr("app.config.RCA_INCIDENTS_MAX_PER_APP", 3)
    ns = "sre-uat"
    detect.ingest_namespace(ns, [_pod(name="pay-a", uid="uid-1", restarts=0)])
    for restarts in range(1, 6):
        detect.ingest_namespace(
            ns,
            [_pod(name="pay-a", uid="uid-1", restarts=restarts, reason="OOMKilled", exit_code=137)],
        )
    rows = store.list_incidents(namespace=ns, app="pay")
    assert len(rows) == 3
    restart_counts = sorted(int(r["restart_count"] or 0) for r in rows)
    assert restart_counts == [3, 4, 5]


def test_list_incidents_keeps_cap_per_app(monkeypatch, tmp_path):
    monkeypatch.setattr("app.config.RCA_DB_PATH", str(tmp_path / "rca.db"))
    monkeypatch.setattr("app.config.RCA_INCIDENTS_MAX_PER_APP", 3)
    ns = "rca-demo"
    for app, uid in (("pay", "uid-pay"), ("ledger", "uid-led")):
        detect.ingest_namespace(ns, [_pod(name=f"{app}-a", uid=uid, app=app)])
        detect.ingest_namespace(
            ns,
            [_pod(name=f"{app}-a", uid=uid, app=app, restarts=1, reason="Error", exit_code=1)],
        )
    rows = store.list_incidents(namespace=ns)
    apps = sorted({r["app"] for r in rows})
    assert apps == ["ledger", "pay"]
    assert len(rows) == 2

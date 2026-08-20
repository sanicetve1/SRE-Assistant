"""Overall status from hops — ignore n/a; soften unreachable traffic probes."""

from app.schemas.apps import AppFlowHop
from app.scanner.app_flows import _overall_from_hops


def test_overall_ignores_na_route_hop():
    hops = [
        AppFlowHop(id="route", label="Route", status="n/a", detail="No route"),
        AppFlowHop(id="service", label="Service", status="pass", detail="ok"),
        AppFlowHop(id="endpoints", label="Endpoints", status="pass", detail="1/1"),
        AppFlowHop(id="pods", label="Pods", status="pass", detail="1 Running"),
        AppFlowHop(id="nodes", label="Nodes", status="pass", detail="node-1"),
    ]
    assert _overall_from_hops(hops) == "pass"


def test_unreachable_traffic_is_warn_when_backends_healthy():
    hops = [
        AppFlowHop(id="route", label="Route", status="pass", detail="host"),
        AppFlowHop(id="traffic", label="Route traffic", status="unavailable", detail="0/5 OK"),
        AppFlowHop(id="service", label="Service", status="pass", detail="ok"),
        AppFlowHop(id="endpoints", label="Endpoints", status="pass", detail="1/1"),
        AppFlowHop(id="pods", label="Pods", status="pass", detail="1 Running"),
    ]
    assert _overall_from_hops(hops) == "warn"


def test_unreachable_traffic_stays_unavailable_without_healthy_backends():
    hops = [
        AppFlowHop(id="route", label="Route", status="pass", detail="host"),
        AppFlowHop(id="traffic", label="Route traffic", status="unavailable", detail="0/5 OK"),
        AppFlowHop(id="service", label="Service", status="pass", detail="ok"),
        AppFlowHop(id="endpoints", label="Endpoints", status="fail", detail="0 ready"),
        AppFlowHop(id="pods", label="Pods", status="fail", detail="No pods"),
    ]
    assert _overall_from_hops(hops) == "fail"

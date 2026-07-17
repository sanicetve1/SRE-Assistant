"""App-scoped filtering for InvestigationSnapshot (D07)."""

from __future__ import annotations

from app import config as app_config
from app.diagnostic.types import EventInfo, InvestigationSnapshot, PodInfo


def strict_scope_enabled() -> bool:
    return getattr(app_config, "DIAGNOSTIC_STRICT_SCOPE", True)


def scope_snapshot(snapshot: InvestigationSnapshot) -> InvestigationSnapshot:
    """Drop neighbor pods/events that do not belong to snapshot.app."""
    if not strict_scope_enabled():
        return snapshot
    app = snapshot.app
    if not app:
        return snapshot
    prefix = f"{app}-"
    snapshot.pods = [
        p for p in snapshot.pods if _pod_matches(p, app, prefix)
    ]
    snapshot.events = filter_neighbor_config_events(
        [e for e in snapshot.events if _event_matches(e, app, prefix)],
        app,
    )
    return snapshot


def _pod_matches(pod: PodInfo, app: str, prefix: str) -> bool:
    return pod.name == app or pod.name.startswith(prefix)


def _event_matches(event: EventInfo, app: str, prefix: str) -> bool:
    blob = f"{event.involved_name} {event.message} {event.reason}".lower()
    app_l = app.lower()
    if app_l in blob or prefix.lower() in blob:
        # Reject clear neighbor configmap names like otherapp-config when
        # message mentions a different app's config — still allow if our app
        # is also mentioned.
        return True
    return False


def filter_neighbor_config_events(
    events: list[EventInfo], app: str
) -> list[EventInfo]:
    """Drop events that cite another app's ConfigMap/Secret as the primary subject."""
    kept: list[EventInfo] = []
    for ev in events:
        msg = (ev.message or "").lower()
        # e.g. ConfigMap ns/flow-broken-config while investigating flow-degraded
        if "configmap" in msg or "secret" in msg:
            # Keep only if our app name appears in the message/involved
            if app.lower() not in msg and app.lower() not in (
                ev.involved_name or ""
            ).lower():
                continue
        kept.append(ev)
    return kept

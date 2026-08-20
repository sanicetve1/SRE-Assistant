"""RCA API: incident list, incident-backed run, and standalone ad-hoc run."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app import config
from app.rca import engine, store
from app.rca.elk_client import allowed_indexes

from .api_models import RcaRunRequest

router = APIRouter(prefix="/api/rca", tags=["rca"])


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@router.get("/status")
def rca_status() -> dict[str, Any]:
    return {
        "elk_configured": bool(config.ELK_URL),
        "index_allowlist": allowed_indexes(),
        "max_window_sec": config.RCA_MAX_WINDOW_SEC,
        "kibana_url": config.ELK_KIBANA_URL or None,
        "incidents_max_per_app": config.RCA_INCIDENTS_MAX_PER_APP,
    }


@router.get("/incidents")
def rca_incidents(
    namespace: str = Query(..., min_length=1),
    app: str | None = None,
) -> dict[str, Any]:
    rows = store.list_incidents(namespace=namespace, app=app)
    return {
        "incidents": rows,
        "max_per_app": config.RCA_INCIDENTS_MAX_PER_APP,
    }


@router.post("/run")
def rca_run(body: RcaRunRequest) -> dict[str, Any]:
    try:
        if body.incident_id:
            return engine.run_rca(incident_id=body.incident_id)
        if not body.from_ or not body.to:
            raise HTTPException(422, "from and to are required when no incident_id is provided")
        from_dt, to_dt = _utc(body.from_), _utc(body.to)
        if from_dt >= to_dt:
            raise HTTPException(422, "from must be earlier than to")
        if (to_dt - from_dt).total_seconds() > config.RCA_MAX_WINDOW_SEC:
            raise HTTPException(
                422, f"RCA window exceeds {config.RCA_MAX_WINDOW_SEC} seconds"
            )
        return engine.run_rca(
            namespace=body.namespace,
            app=body.app,
            index=body.index,
            window_from=from_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            window_to=to_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            pod=body.pod,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, f"RCA run failed: {exc}") from exc

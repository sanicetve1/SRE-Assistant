"""Pydantic models for RCA HTTP API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class RcaRunRequest(BaseModel):
    incident_id: str | None = None
    app: str | None = None
    namespace: str | None = None
    index: str | None = None
    from_: datetime | None = Field(default=None, alias="from")
    to: datetime | None = None
    pod: str | None = None
    model_config = {"populate_by_name": True}

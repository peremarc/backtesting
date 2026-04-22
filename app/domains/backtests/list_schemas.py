from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class BacktestRunListItemRead(BaseModel):
    run_id: str
    name: str
    status: str
    engine: str
    dataset_version: str
    requested_by: str | None = None
    source_app: str | None = None
    submitted_at: datetime
    completed_at: datetime | None = None


class BacktestRunListRead(BaseModel):
    items: list[BacktestRunListItemRead]

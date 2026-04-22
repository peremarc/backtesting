from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class BacktestCompareRequest(BaseModel):
    run_ids: list[str] = Field(min_length=2)
    headline_metric: Literal["total_return_pct"] = "total_return_pct"

    @field_validator("run_ids")
    @classmethod
    def validate_run_ids(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        duplicates: list[str] = []
        seen: set[str] = set()
        for item in value:
            run_id = item.strip()
            if not run_id:
                raise ValueError("run_ids must not contain blank entries")
            if run_id in seen and run_id not in duplicates:
                duplicates.append(run_id)
            seen.add(run_id)
            normalized.append(run_id)
        if duplicates:
            raise ValueError(f"run_ids contains duplicate entries: {', '.join(duplicates)}")
        return normalized


class BacktestCompareMetricScopeRead(BaseModel):
    scope: Literal["overall", "in_sample", "out_of_sample"]
    payload: dict[str, Any]


class BacktestCompareRunRead(BaseModel):
    run_id: str
    name: str
    status: str
    engine: str
    dataset_version: str
    submitted_at: datetime
    completed_at: datetime | None = None
    headline_metric: str
    headline_value: float | None = None
    split_summary: dict[str, Any] | None = None
    scopes: list[BacktestCompareMetricScopeRead]


class BacktestCompareRead(BaseModel):
    headline_metric: str
    ordered_run_ids: list[str]
    items: list[BacktestCompareRunRead]

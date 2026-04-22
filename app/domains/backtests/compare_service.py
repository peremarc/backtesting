from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import BacktestMetricSnapshot, BacktestRun
from app.domains.backtests.compare_schemas import (
    BacktestCompareMetricScopeRead,
    BacktestCompareRead,
    BacktestCompareRunRead,
)


class BacktestCompareNotFoundError(ValueError):
    pass


class BacktestCompareConflictError(ValueError):
    pass


class BacktestCompareService:
    def compare_runs(
        self,
        session: Session,
        *,
        run_ids: list[str],
        headline_metric: str,
    ) -> BacktestCompareRead:
        runs = list(session.scalars(select(BacktestRun).where(BacktestRun.id.in_(run_ids))).all())
        runs_by_id = {run.id: run for run in runs}
        missing = [run_id for run_id in run_ids if run_id not in runs_by_id]
        if missing:
            raise BacktestCompareNotFoundError(f"Backtest runs not found: {', '.join(missing)}")

        metric_rows = list(
            session.scalars(
                select(BacktestMetricSnapshot)
                .where(BacktestMetricSnapshot.run_id.in_(run_ids))
                .order_by(
                    BacktestMetricSnapshot.run_id.asc(),
                    BacktestMetricSnapshot.scope.asc(),
                    BacktestMetricSnapshot.id.asc(),
                )
            ).all()
        )
        metrics_by_run: dict[str, list[BacktestMetricSnapshot]] = {run_id: [] for run_id in run_ids}
        for row in metric_rows:
            metrics_by_run.setdefault(row.run_id, []).append(row)

        items: list[BacktestCompareRunRead] = []
        for run_id in run_ids:
            run = runs_by_id[run_id]
            if run.status != "completed":
                raise BacktestCompareConflictError(f"Backtest run is not completed: {run_id}")

            rows = metrics_by_run.get(run_id, [])
            if not rows:
                raise BacktestCompareConflictError(f"Backtest run has no persisted metrics: {run_id}")

            scopes = [
                BacktestCompareMetricScopeRead(scope=row.scope, payload=dict(row.payload or {}))
                for row in rows
            ]
            overall = next((scope.payload for scope in scopes if scope.scope == "overall"), None)
            if overall is None:
                raise BacktestCompareConflictError(f"Backtest run has no overall metrics: {run_id}")

            items.append(
                BacktestCompareRunRead(
                    run_id=run.id,
                    name=run.name,
                    status=run.status,
                    engine=run.engine,
                    dataset_version=run.dataset_version,
                    submitted_at=run.submitted_at,
                    completed_at=run.completed_at,
                    headline_metric=headline_metric,
                    headline_value=_coerce_float(overall.get(headline_metric)),
                    split_summary=_split_summary(run.result_payload),
                    scopes=scopes,
                )
            )

        items.sort(key=lambda item: (item.headline_value is None, -(item.headline_value or 0.0), item.run_id))
        return BacktestCompareRead(
            headline_metric=headline_metric,
            ordered_run_ids=[item.run_id for item in items],
            items=items,
        )


def _coerce_float(value) -> float | None:
    if value is None:
        return None
    return float(value)


def _split_summary(payload) -> dict | None:
    if not isinstance(payload, dict):
        return None
    split_summary = payload.get("split_summary")
    if not isinstance(split_summary, dict):
        return None
    return dict(split_summary)

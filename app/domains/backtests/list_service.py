from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import BacktestRun
from app.domains.backtests.list_schemas import BacktestRunListItemRead, BacktestRunListRead


class BacktestListService:
    def list_runs(
        self,
        session: Session,
        *,
        status_filter: str | None = None,
        engine: str | None = None,
    ) -> BacktestRunListRead:
        statement = select(BacktestRun).order_by(BacktestRun.submitted_at.desc(), BacktestRun.id.desc())
        if status_filter:
            statement = statement.where(BacktestRun.status == status_filter)
        if engine:
            statement = statement.where(BacktestRun.engine == engine)

        runs = list(session.scalars(statement).all())
        return BacktestRunListRead(
            items=[
                BacktestRunListItemRead(
                    run_id=run.id,
                    name=run.name,
                    status=run.status,
                    engine=run.engine,
                    dataset_version=run.dataset_version,
                    requested_by=run.requested_by,
                    source_app=run.source_app,
                    submitted_at=run.submitted_at,
                    completed_at=run.completed_at,
                )
                for run in runs
            ]
        )

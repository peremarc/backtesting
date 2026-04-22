from __future__ import annotations

from datetime import UTC, datetime
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    BacktestArtifact,
    BacktestEquityPoint,
    BacktestMetricSnapshot,
    BacktestRun,
    BacktestTrade,
)
from app.domains.backtests.datasets import preview_dataset_version
from app.domains.backtests.engine import EngineResult, RunCancelled, run_backtest_spec
from app.domains.backtests.schemas import (
    BacktestArtifactRead,
    BacktestArtifactsRead,
    BacktestEquityPointRead,
    BacktestEquityRead,
    BacktestMetricScopeRead,
    BacktestMetricsRead,
    BacktestRunRead,
    BacktestSpec,
    BacktestTradeRead,
    BacktestTradesRead,
)


class BacktestNotFoundError(ValueError):
    pass


class BacktestService:
    def __init__(self) -> None:
        self.settings = get_settings()

    def create_run(self, session: Session, *, spec: BacktestSpec) -> BacktestRun:
        run = BacktestRun(
            name=spec.name,
            status="queued",
            engine=spec.strategy.engine,
            spec_version=spec.spec_version,
            dataset_version=preview_dataset_version(spec),
            requested_by=spec.source.requested_by,
            source_app=spec.source.source_app,
            submitted_at=datetime.now(UTC),
            spec_payload=spec.model_dump(mode="json"),
            result_payload=None,
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        return run

    def rerun(self, session: Session, *, run_id: str) -> BacktestRun:
        source_run = self.get_run(session, run_id)
        spec = BacktestSpec.model_validate(source_run.spec_payload)
        return self.create_run(session, spec=spec)

    def get_run(self, session: Session, run_id: str) -> BacktestRun:
        run = session.get(BacktestRun, run_id)
        if run is None:
            raise BacktestNotFoundError(f"Backtest run not found: {run_id}")
        return run

    def execute_run(self, session: Session, *, run_id: str) -> BacktestRun:
        run = self.get_run(session, run_id)
        if run.status in {"completed", "failed", "cancelled"}:
            return run
        if run.cancel_requested or run.status == "cancel_requested":
            run.status = "cancelled"
            run.completed_at = datetime.now(UTC)
            session.add(run)
            session.commit()
            return run

        spec = BacktestSpec.model_validate(run.spec_payload)
        run.status = "running"
        run.started_at = datetime.now(UTC)
        run.error_code = None
        run.error_message = None
        session.add(run)
        session.commit()
        session.refresh(run)

        def cancel_requested() -> bool:
            session.refresh(run, attribute_names=["cancel_requested", "status"])
            return bool(run.cancel_requested) or run.status == "cancel_requested"

        try:
            result = run_backtest_spec(spec, cancel_requested=cancel_requested)
        except RunCancelled:
            run.status = "cancelled"
            run.completed_at = datetime.now(UTC)
            session.add(run)
            session.commit()
            return run
        except Exception as exc:
            run.status = "failed"
            run.completed_at = datetime.now(UTC)
            run.error_code = "engine_failure"
            run.error_message = str(exc)
            session.add(run)
            session.commit()
            return run

        self._persist_result(session, run=run, result=result)
        return run

    def cancel_run(self, session: Session, *, run_id: str) -> BacktestRun:
        run = self.get_run(session, run_id)
        if run.status in {"completed", "failed", "cancelled"}:
            return run
        run.cancel_requested = True
        if run.status == "queued":
            run.status = "cancelled"
            run.completed_at = datetime.now(UTC)
        else:
            run.status = "cancel_requested"
        session.add(run)
        session.commit()
        session.refresh(run)
        return run

    def list_metrics(self, session: Session, *, run_id: str) -> BacktestMetricsRead:
        run = self.get_run(session, run_id)
        items = list(
            session.scalars(
                select(BacktestMetricSnapshot)
                .where(BacktestMetricSnapshot.run_id == run_id)
                .order_by(BacktestMetricSnapshot.scope.asc())
            ).all()
        )
        return BacktestMetricsRead(
            run_id=run.id,
            status=run.status,
            items=[BacktestMetricScopeRead(scope=item.scope, payload=dict(item.payload or {})) for item in items],
        )

    def list_trades(self, session: Session, *, run_id: str) -> BacktestTradesRead:
        run = self.get_run(session, run_id)
        items = list(
            session.scalars(
                select(BacktestTrade)
                .where(BacktestTrade.run_id == run_id)
                .order_by(BacktestTrade.scope.asc(), BacktestTrade.entry_date.asc(), BacktestTrade.id.asc())
            ).all()
        )
        return BacktestTradesRead(
            run_id=run.id,
            status=run.status,
            items=[
                BacktestTradeRead(
                    id=item.id,
                    scope=item.scope,
                    symbol=item.symbol,
                    side=item.side,
                    entry_date=item.entry_date,
                    exit_date=item.exit_date,
                    entry_price=item.entry_price,
                    exit_price=item.exit_price,
                    quantity=item.quantity,
                    pnl_abs=item.pnl_abs,
                    pnl_pct=item.pnl_pct,
                    bars_held=item.bars_held,
                    exit_reason=item.exit_reason,
                )
                for item in items
            ],
        )

    def list_equity(self, session: Session, *, run_id: str) -> BacktestEquityRead:
        run = self.get_run(session, run_id)
        items = list(
            session.scalars(
                select(BacktestEquityPoint)
                .where(BacktestEquityPoint.run_id == run_id)
                .order_by(BacktestEquityPoint.scope.asc(), BacktestEquityPoint.trade_date.asc(), BacktestEquityPoint.id.asc())
            ).all()
        )
        return BacktestEquityRead(
            run_id=run.id,
            status=run.status,
            items=[
                BacktestEquityPointRead(
                    scope=item.scope,
                    trade_date=item.trade_date,
                    equity=item.equity,
                    cash=item.cash,
                    position_value=item.position_value,
                )
                for item in items
            ],
        )

    def list_artifacts(self, session: Session, *, run_id: str) -> BacktestArtifactsRead:
        run = self.get_run(session, run_id)
        items = list(
            session.scalars(
                select(BacktestArtifact)
                .where(BacktestArtifact.run_id == run_id)
                .order_by(BacktestArtifact.artifact_type.asc(), BacktestArtifact.id.asc())
            ).all()
        )
        return BacktestArtifactsRead(
            run_id=run.id,
            status=run.status,
            items=[
                BacktestArtifactRead(
                    artifact_type=item.artifact_type,
                    content_type=item.content_type,
                    file_path=item.file_path,
                    size_bytes=item.size_bytes,
                    payload=dict(item.payload or {}) if item.payload is not None else None,
                )
                for item in items
            ],
        )

    @staticmethod
    def to_read_model(run: BacktestRun) -> BacktestRunRead:
        return BacktestRunRead(
            run_id=run.id,
            status=run.status,
            name=run.name,
            engine=run.engine,
            spec_version=run.spec_version,
            dataset_version=run.dataset_version,
            requested_by=run.requested_by,
            source_app=run.source_app,
            cancel_requested=run.cancel_requested,
            submitted_at=run.submitted_at,
            started_at=run.started_at,
            completed_at=run.completed_at,
            error_code=run.error_code,
            error_message=run.error_message,
            result_summary=dict(run.result_payload or {}) if run.result_payload is not None else None,
        )

    def _persist_result(self, session: Session, *, run: BacktestRun, result: EngineResult) -> None:
        session.query(BacktestMetricSnapshot).filter(BacktestMetricSnapshot.run_id == run.id).delete()
        session.query(BacktestTrade).filter(BacktestTrade.run_id == run.id).delete()
        session.query(BacktestEquityPoint).filter(BacktestEquityPoint.run_id == run.id).delete()
        session.query(BacktestArtifact).filter(BacktestArtifact.run_id == run.id).delete()
        session.commit()

        for scope, payload in result.metrics_by_scope.items():
            session.add(BacktestMetricSnapshot(run_id=run.id, scope=scope, payload=payload))
        for trade in result.trades:
            session.add(
                BacktestTrade(
                    run_id=run.id,
                    scope=trade.scope,
                    symbol=trade.symbol,
                    side=trade.side,
                    entry_date=trade.entry_date,
                    exit_date=trade.exit_date,
                    entry_price=trade.entry_price,
                    exit_price=trade.exit_price,
                    quantity=trade.quantity,
                    pnl_abs=trade.pnl_abs,
                    pnl_pct=trade.pnl_pct,
                    bars_held=trade.bars_held,
                    exit_reason=trade.exit_reason,
                )
            )
        for point in result.equity_points:
            session.add(
                BacktestEquityPoint(
                    run_id=run.id,
                    scope=point.scope,
                    trade_date=point.trade_date,
                    equity=point.equity,
                    cash=point.cash,
                    position_value=point.position_value,
                )
            )

        artifact_dir = self.settings.artifact_dir / run.id
        artifact_dir.mkdir(parents=True, exist_ok=True)
        artifacts = {
            "dataset_snapshot": {
                "path": artifact_dir / "dataset_snapshot.json",
                "payload": {
                    "run_id": run.id,
                    "dataset_version": result.dataset_snapshot.dataset_version,
                    "metadata": result.dataset_snapshot.metadata,
                },
                "content_type": "application/json",
                "db_payload_mode": "full",
            },
            "metrics": {
                "path": artifact_dir / "metrics.json",
                "payload": {
                    "run_id": run.id,
                    "dataset_version": result.dataset_snapshot.dataset_version,
                    "items": result.metrics_by_scope,
                },
                "content_type": "application/json",
                "db_payload_mode": "relative_path",
            },
            "trades": {
                "path": artifact_dir / "trades.json",
                "payload": {"run_id": run.id, "items": [trade.__dict__ for trade in result.trades]},
                "content_type": "application/json",
                "db_payload_mode": "relative_path",
            },
            "equity": {
                "path": artifact_dir / "equity.json",
                "payload": {"run_id": run.id, "items": [point.__dict__ for point in result.equity_points]},
                "content_type": "application/json",
                "db_payload_mode": "relative_path",
            },
        }

        for artifact_type, artifact in artifacts.items():
            serializable = json.loads(json.dumps(artifact["payload"], default=_json_default))
            artifact_path = artifact["path"]
            artifact_path.write_text(json.dumps(serializable, indent=2), encoding="utf-8")
            db_payload = serializable
            if artifact["db_payload_mode"] == "relative_path":
                db_payload = {"relative_path": str(artifact_path.relative_to(self.settings.data_dir.parent))}
            session.add(
                BacktestArtifact(
                    run_id=run.id,
                    artifact_type=artifact_type,
                    content_type=artifact["content_type"],
                    file_path=str(artifact_path.relative_to(self.settings.data_dir.parent)),
                    size_bytes=artifact_path.stat().st_size,
                    payload=db_payload,
                )
            )

        run.status = "completed"
        run.cancel_requested = False
        run.completed_at = datetime.now(UTC)
        run.dataset_version = result.dataset_snapshot.dataset_version
        run.result_payload = result.result_summary
        session.add(run)
        session.commit()
        session.refresh(run)


def _json_default(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value

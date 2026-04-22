from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.domains.backtests.list_schemas import BacktestRunListRead
from app.domains.backtests.list_service import BacktestListService
from app.domains.backtests.runtime import get_backtest_runtime
from app.domains.backtests.schemas import (
    BacktestArtifactsRead,
    BacktestEquityRead,
    BacktestMetricsRead,
    BacktestRunRead,
    BacktestSpec,
    BacktestTradesRead,
)
from app.domains.backtests.service import (
    BacktestArtifactNotFoundError,
    BacktestNotFoundError,
    BacktestService,
)

router = APIRouter()


def get_service() -> BacktestService:
    return BacktestService()


def get_list_service() -> BacktestListService:
    return BacktestListService()


@router.post("", response_model=BacktestRunRead, status_code=status.HTTP_202_ACCEPTED)
def create_backtest_run(
    payload: BacktestSpec,
    session: Session = Depends(get_db_session),
    service: BacktestService = Depends(get_service),
) -> BacktestRunRead:
    run = service.create_run(session, spec=payload)
    get_backtest_runtime().submit(run.id)
    return service.to_read_model(run)


@router.get("", response_model=BacktestRunListRead)
def list_backtest_runs(
    status_filter: str | None = None,
    engine: str | None = None,
    session: Session = Depends(get_db_session),
    service: BacktestListService = Depends(get_list_service),
) -> BacktestRunListRead:
    return service.list_runs(session, status_filter=status_filter, engine=engine)


@router.get("/{run_id}", response_model=BacktestRunRead)
def get_backtest_run(
    run_id: str,
    session: Session = Depends(get_db_session),
    service: BacktestService = Depends(get_service),
) -> BacktestRunRead:
    try:
        return service.to_read_model(service.get_run(session, run_id))
    except BacktestNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{run_id}/rerun", response_model=BacktestRunRead, status_code=status.HTTP_202_ACCEPTED)
def rerun_backtest_run(
    run_id: str,
    session: Session = Depends(get_db_session),
    service: BacktestService = Depends(get_service),
) -> BacktestRunRead:
    try:
        run = service.rerun(session, run_id=run_id)
    except BacktestNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    get_backtest_runtime().submit(run.id)
    return service.to_read_model(run)


@router.get("/{run_id}/metrics", response_model=BacktestMetricsRead)
def get_backtest_metrics(
    run_id: str,
    session: Session = Depends(get_db_session),
    service: BacktestService = Depends(get_service),
) -> BacktestMetricsRead:
    try:
        return service.list_metrics(session, run_id=run_id)
    except BacktestNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{run_id}/trades", response_model=BacktestTradesRead)
def get_backtest_trades(
    run_id: str,
    session: Session = Depends(get_db_session),
    service: BacktestService = Depends(get_service),
) -> BacktestTradesRead:
    try:
        return service.list_trades(session, run_id=run_id)
    except BacktestNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{run_id}/equity", response_model=BacktestEquityRead)
def get_backtest_equity(
    run_id: str,
    session: Session = Depends(get_db_session),
    service: BacktestService = Depends(get_service),
) -> BacktestEquityRead:
    try:
        return service.list_equity(session, run_id=run_id)
    except BacktestNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{run_id}/artifacts", response_model=BacktestArtifactsRead)
def get_backtest_artifacts(
    run_id: str,
    session: Session = Depends(get_db_session),
    service: BacktestService = Depends(get_service),
) -> BacktestArtifactsRead:
    try:
        return service.list_artifacts(session, run_id=run_id)
    except BacktestNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{run_id}/artifacts/{artifact_type}")
def download_backtest_artifact(
    run_id: str,
    artifact_type: str,
    session: Session = Depends(get_db_session),
    service: BacktestService = Depends(get_service),
) -> FileResponse:
    try:
        artifact = service.get_artifact(session, run_id=run_id, artifact_type=artifact_type)
        artifact_path = service.resolve_artifact_path(artifact)
    except (BacktestNotFoundError, BacktestArtifactNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(
        path=artifact_path,
        media_type=artifact.content_type,
        filename=artifact_path.name,
    )


@router.post("/{run_id}/cancel", response_model=BacktestRunRead)
def cancel_backtest_run(
    run_id: str,
    session: Session = Depends(get_db_session),
    service: BacktestService = Depends(get_service),
) -> BacktestRunRead:
    try:
        return service.to_read_model(service.cancel_run(session, run_id=run_id))
    except BacktestNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

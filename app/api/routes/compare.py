from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.domains.backtests.compare_schemas import BacktestCompareRead, BacktestCompareRequest
from app.domains.backtests.compare_service import (
    BacktestCompareConflictError,
    BacktestCompareNotFoundError,
    BacktestCompareService,
)

router = APIRouter()


def get_service() -> BacktestCompareService:
    return BacktestCompareService()


@router.post("/compare", response_model=BacktestCompareRead)
def compare_backtest_runs(
    payload: BacktestCompareRequest,
    session: Session = Depends(get_db_session),
    service: BacktestCompareService = Depends(get_service),
) -> BacktestCompareRead:
    try:
        return service.compare_runs(
            session,
            run_ids=payload.run_ids,
            headline_metric=payload.headline_metric,
        )
    except BacktestCompareNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except BacktestCompareConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

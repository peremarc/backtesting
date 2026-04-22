from fastapi import APIRouter

from app.core.config import get_settings
from app.domains.backtests.schemas import CapabilitiesRead, HealthRead

router = APIRouter()


@router.get("/health", response_model=HealthRead)
def healthcheck() -> HealthRead:
    return HealthRead(status="ok")


@router.get("/capabilities", response_model=CapabilitiesRead)
def capabilities() -> CapabilitiesRead:
    settings = get_settings()
    return CapabilitiesRead(
        service=settings.app_name,
        version=settings.app_version,
        engines=[settings.default_engine],
        supported_data_sources=["synthetic_demo", "inline_bars"],
        supported_timeframes=[settings.default_timeframe],
        supported_entry_rules=["breakout_high"],
        supported_exit_rules=["risk_or_time"],
        validation_modes=["date_ratio"],
    )

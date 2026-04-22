from fastapi import APIRouter

from app.core.config import get_settings
from app.domains.backtests.ai_context import (
    ARTIFACT_TYPES,
    RESULT_SCOPES,
    RUN_STATUSES,
    SUPPORTED_DATA_SOURCES,
    SUPPORTED_ENTRY_RULES,
    SUPPORTED_EXIT_RULES,
    SUPPORTED_STRATEGY_TEMPLATES,
    SUPPORTED_TIMEFRAMES,
    SUPPORTED_VALIDATION_MODES,
    TERMINAL_RUN_STATUSES,
    build_discovery_paths,
)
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
        discovery=build_discovery_paths(settings.api_prefix),
        engines=[settings.default_engine],
        supported_data_sources=list(SUPPORTED_DATA_SOURCES),
        supported_timeframes=list(SUPPORTED_TIMEFRAMES),
        supported_entry_rules=list(SUPPORTED_ENTRY_RULES),
        supported_exit_rules=list(SUPPORTED_EXIT_RULES),
        supported_strategy_templates=list(SUPPORTED_STRATEGY_TEMPLATES),
        validation_modes=list(SUPPORTED_VALIDATION_MODES),
        run_statuses=list(RUN_STATUSES),
        terminal_run_statuses=list(TERMINAL_RUN_STATUSES),
        result_scopes=list(RESULT_SCOPES),
        artifact_types=list(ARTIFACT_TYPES),
    )

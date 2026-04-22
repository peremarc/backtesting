from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache
import html
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from app.core.config import get_settings

router = APIRouter()

TEMPLATE_PATH = Path(__file__).with_name("playground.html")


@lru_cache
def _load_template() -> str:
    return TEMPLATE_PATH.read_text(encoding="utf-8")


@router.get("/playground", include_in_schema=False)
def playground() -> HTMLResponse:
    settings = get_settings()
    default_end = date.today()
    default_start = default_end - timedelta(days=365)
    html_page = (
        _load_template()
        .replace("__SERVICE_NAME__", html.escape(settings.app_name))
        .replace("__SERVICE_VERSION__", html.escape(settings.app_version))
        .replace("__API_PREFIX__", html.escape(settings.api_prefix))
        .replace("__DEFAULT_TICKER__", "AAPL")
        .replace("__DEFAULT_START__", default_start.isoformat())
        .replace("__DEFAULT_END__", default_end.isoformat())
    )
    return HTMLResponse(html_page)

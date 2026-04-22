from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse

from app.core.config import get_settings
from app.domains.backtests.ai_context import build_ai_context
from app.domains.backtests.schemas import AIContextRead

router = APIRouter()


def _public_base_url(request: Request) -> str:
    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip()
    forwarded_host = request.headers.get("x-forwarded-host", "").split(",")[0].strip()
    host = forwarded_host or request.headers.get("host", "").split(",")[0].strip()
    scheme = forwarded_proto or request.url.scheme
    if host:
        return f"{scheme}://{host}"
    return str(request.base_url).rstrip("/")


@router.get("/ai/context", response_model=AIContextRead)
@router.get("/ai/help", response_model=AIContextRead)
def ai_context(request: Request, format: Literal["json", "text"] = "json"):
    payload = build_ai_context(get_settings(), _public_base_url(request))
    if format == "text":
        return PlainTextResponse(payload.assistant_prompt)
    return payload

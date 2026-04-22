from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse

from app.api.router import api_router
from app.api.routes.ai import router as ai_router
from app.core.config import get_settings
import app.db.models  # noqa: F401
from app.db.base import Base
from app.db.session import get_engine
from app.domains.backtests.runtime import get_backtest_runtime
from app.ui import router as playground_router


def initialize_database() -> None:
    Base.metadata.create_all(bind=get_engine())


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    initialize_database()
    runtime = get_backtest_runtime()
    runtime.boot()
    try:
        yield
    finally:
        runtime.shutdown()


def create_app() -> FastAPI:
    settings = get_settings()
    initialize_database()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "API-first daily OHLCV backtesting service for reproducible research runs, "
            "artifacts, and lightweight strategy experimentation."
        ),
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.include_router(ai_router)
    app.include_router(playground_router)
    app.include_router(api_router, prefix=settings.api_prefix)

    @app.get("/", include_in_schema=False)
    def root(request: Request):
        accept = request.headers.get("accept", "")
        if "text/html" in accept:
            return RedirectResponse(url="/playground", status_code=307)
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "redoc": "/redoc",
            "openapi": "/openapi.json",
            "health": f"{settings.api_prefix}/health",
            "capabilities": f"{settings.api_prefix}/capabilities",
            "ai_context": "/ai/context",
            "ai_help": "/ai/help",
            "api_prefix": settings.api_prefix,
            "playground": "/playground",
        }

    return app


app = create_app()

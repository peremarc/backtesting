from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.core.config import get_settings
import app.db.models  # noqa: F401
from app.db.base import Base
from app.db.session import get_engine
from app.domains.backtests.runtime import get_backtest_runtime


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
        lifespan=lifespan,
    )
    app.include_router(api_router, prefix=settings.api_prefix)

    @app.get("/", include_in_schema=False)
    def root() -> dict:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "health": f"{settings.api_prefix}/health",
            "capabilities": f"{settings.api_prefix}/capabilities",
            "api_prefix": settings.api_prefix,
        }

    return app


app = create_app()

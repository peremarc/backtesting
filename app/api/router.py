from fastapi import APIRouter

from app.api.routes.backtests import router as backtests_router
from app.api.routes.compare import router as compare_router
from app.api.routes.system import router as system_router

api_router = APIRouter()
api_router.include_router(system_router)
api_router.include_router(compare_router, prefix="/backtests", tags=["backtests"])
api_router.include_router(backtests_router, prefix="/backtests", tags=["backtests"])

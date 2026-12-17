from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..api.schemas import HealthResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", response_model=HealthResponse)
async def live() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get(
    "/ready",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse}},
)
async def ready(request: Request) -> HealthResponse | JSONResponse:
    try:
        await request.app.state.db.ping()
    except Exception:
        logger.exception("platform readiness check failed")
        return JSONResponse(
            status_code=503,
            content=HealthResponse(status="not_ready").model_dump(mode="json"),
        )
    return HealthResponse(status="ready")

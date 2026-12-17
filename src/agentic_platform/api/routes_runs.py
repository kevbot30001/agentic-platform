from __future__ import annotations

from uuid import UUID

from agentic_sdk.contracts import ErrorResponse
from fastapi import APIRouter, Depends, Request

from ..domain.errors import not_implemented
from ..services import core
from .deps import require_user
from .schemas import RunRead

router = APIRouter(
    prefix="/api/v1",
    tags=["runs"],
    dependencies=[Depends(require_user)],
)


@router.get(
    "/runs/{run_id}",
    response_model=RunRead,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_run(run_id: UUID, request: Request) -> RunRead:
    return await core.get_run(request.app.state.settings, run_id)


@router.post(
    "/runs/{run_id}/cancel",
    status_code=202,
    response_model=RunRead,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
async def cancel_run(run_id: str) -> RunRead:
    raise not_implemented("Run cancellation")

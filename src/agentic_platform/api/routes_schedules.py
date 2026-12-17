from __future__ import annotations

from agentic_sdk.contracts import ErrorResponse
from fastapi import APIRouter, Depends, Query

from ..domain.errors import not_implemented
from .deps import require_user
from .schemas import (
    Page,
    ScheduleCreateRequest,
    ScheduleRead,
    ScheduleUpdateRequest,
)

router = APIRouter(
    prefix="/api/v1",
    tags=["schedules"],
    dependencies=[Depends(require_user)],
)


@router.get(
    "/schedules",
    response_model=Page[ScheduleRead],
    responses={401: {"model": ErrorResponse}},
)
async def list_schedules(
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
) -> Page[ScheduleRead]:
    raise not_implemented("Schedule listing")


@router.post(
    "/schedules",
    status_code=201,
    response_model=ScheduleRead,
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def create_schedule(payload: ScheduleCreateRequest) -> ScheduleRead:
    raise not_implemented("Schedule creation")


@router.get(
    "/schedules/{schedule_id}",
    response_model=ScheduleRead,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_schedule(schedule_id: str) -> ScheduleRead:
    raise not_implemented("Schedule inspection")


@router.put(
    "/schedules/{schedule_id}",
    response_model=ScheduleRead,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def update_schedule(schedule_id: str, payload: ScheduleUpdateRequest) -> ScheduleRead:
    raise not_implemented("Schedule update")


@router.post(
    "/schedules/{schedule_id}/pause",
    response_model=ScheduleRead,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def pause_schedule(schedule_id: str) -> ScheduleRead:
    raise not_implemented("Schedule pausing")


@router.post(
    "/schedules/{schedule_id}/resume",
    response_model=ScheduleRead,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def resume_schedule(schedule_id: str) -> ScheduleRead:
    raise not_implemented("Schedule resuming")


@router.delete(
    "/schedules/{schedule_id}",
    status_code=204,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def delete_schedule(schedule_id: str) -> None:
    raise not_implemented("Schedule deletion")

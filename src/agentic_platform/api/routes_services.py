from __future__ import annotations

from agentic_sdk.contracts import ErrorResponse
from fastapi import APIRouter, Depends, Query, Request

from ..domain.errors import not_implemented
from ..services import core
from .deps import require_user
from .schemas import (
    ConfigRevisionResponse,
    ConfigUpdateRequest,
    Page,
    RunCreateRequest,
    RunRead,
    ServiceCreateRequest,
    ServiceSummary,
)

router = APIRouter(
    prefix="/api/v1",
    tags=["services"],
    dependencies=[Depends(require_user)],
)


@router.post("/services", status_code=201)
async def create_service(payload: ServiceCreateRequest, request: Request) -> dict:
    return await core.register_service(
        request.app.state.settings,
        service_id=payload.id,
        agent_type=payload.agent_type,
        display_name=payload.display_name,
    )


@router.get(
    "/services",
    response_model=Page[ServiceSummary],
    responses={401: {"model": ErrorResponse}},
)
async def list_services(
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
) -> Page[ServiceSummary]:
    raise not_implemented("Service listing")


@router.get(
    "/services/{service_id}/config",
    response_model=ConfigRevisionResponse,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_service_config(service_id: str, request: Request) -> ConfigRevisionResponse:
    return await core.latest_config(request.app.state.settings, service_id)


@router.put(
    "/services/{service_id}/config",
    response_model=ConfigRevisionResponse,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def put_service_config(
    service_id: str, payload: ConfigUpdateRequest, request: Request
) -> ConfigRevisionResponse:
    return await core.put_config(
        request.app.state.settings,
        service_id,
        expected_revision=payload.expected_revision,
        config=payload.config,
        source=payload.source.value,
        note=payload.note,
    )


@router.post(
    "/services/{service_id}/runs",
    status_code=202,
    response_model=RunRead,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def create_service_run(
    service_id: str, payload: RunCreateRequest, request: Request
) -> RunRead:
    from ..queue import dispatch_run

    return await core.create_run(request.app.state.settings, service_id, payload, dispatch_run)

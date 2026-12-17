from __future__ import annotations

from uuid import UUID

from agentic_sdk.contracts import ErrorResponse
from fastapi import APIRouter, Depends, Query, Request

from ..services import core
from .deps import require_user
from .schemas import Page, ReportDetail, ReportSummary

router = APIRouter(
    prefix="/api/v1",
    tags=["reports"],
    dependencies=[Depends(require_user)],
)


@router.get(
    "/reports",
    response_model=Page[ReportSummary],
    responses={401: {"model": ErrorResponse}},
)
async def list_reports(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
    service_id: str | None = Query(default=None),
) -> Page[ReportSummary]:
    return await core.list_reports(
        request.app.state.settings, limit=limit, cursor=cursor, service_id=service_id
    )


@router.get(
    "/reports/{report_id}",
    response_model=ReportDetail,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_report(report_id: UUID, request: Request) -> ReportDetail:
    return await core.get_report(request.app.state.settings, report_id)

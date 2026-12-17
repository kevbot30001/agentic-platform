from __future__ import annotations

from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.templating import Jinja2Templates

from ..api.deps import require_user
from ..api.schemas import AuthenticatedUser
from ..services import core

TEMPLATES_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(include_in_schema=False)


def _context(request: Request, user: AuthenticatedUser | None, **extra) -> dict:
    return {
        "settings": request.app.state.settings,
        "user": user,
        "current_path": request.url.path,
        **extra,
    }


@router.get("/login")
async def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "settings": request.app.state.settings,
            "user": None,
            "current_path": request.url.path,
        },
    )


@router.get("/")
async def dashboard(request: Request, user: AuthenticatedUser = Depends(require_user)):
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context=_context(request, user),
    )


@router.get("/reports")
async def reports_page(request: Request, user: AuthenticatedUser = Depends(require_user)):
    reports = await core.list_reports(request.app.state.settings)
    return templates.TemplateResponse(
        request=request,
        name="reports.html",
        context=_context(request, user, reports=reports.items),
    )


@router.get("/reports/{report_id}")
async def report_page(
    report_id: UUID, request: Request, user: AuthenticatedUser = Depends(require_user)
):
    report = await core.get_report(request.app.state.settings, report_id)
    return templates.TemplateResponse(
        request=request,
        name="report.html",
        context=_context(
            request,
            user,
            report=report.envelope,
            report_id=report.id,
            revision=report.revision,
            published_at=report.published_at,
        ),
    )


@router.get("/services")
async def services_page(request: Request, user: AuthenticatedUser = Depends(require_user)):
    return templates.TemplateResponse(
        request=request,
        name="placeholder.html",
        context=_context(
            request,
            user,
            page_title="Services",
            description=(
                "Service status, versions, contracts, configuration revisions, and "
                "last successful collection will appear here."
            ),
        ),
    )


@router.get("/runs")
async def runs_page(request: Request, user: AuthenticatedUser = Depends(require_user)):
    return templates.TemplateResponse(
        request=request,
        name="placeholder.html",
        context=_context(
            request,
            user,
            page_title="Runs",
            description=(
                "Run history will show execution state, attempts, configuration "
                "revisions, errors, and links to published reports."
            ),
        ),
    )


@router.get("/schedules")
async def schedules_page(request: Request, user: AuthenticatedUser = Depends(require_user)):
    return templates.TemplateResponse(
        request=request,
        name="placeholder.html",
        context=_context(
            request,
            user,
            page_title="Schedules",
            description=(
                "Schedule controls will support create, edit, pause, resume, and delete "
                "with timezone and missed-run policy visibility."
            ),
        ),
    )


@router.get("/settings")
async def settings_page(request: Request, user: AuthenticatedUser = Depends(require_user)):
    return templates.TemplateResponse(
        request=request,
        name="placeholder.html",
        context=_context(
            request,
            user,
            page_title="Settings",
            description=(
                "Settings will host YAML config import/export, Telegram pairing, "
                "notification preferences, and account sessions."
            ),
        ),
    )


@router.get("/saved")
async def saved_page(request: Request, user: AuthenticatedUser = Depends(require_user)):
    return templates.TemplateResponse(
        request=request,
        name="placeholder.html",
        context=_context(
            request,
            user,
            page_title="Saved items",
            description="Saved jobs and papers, along with dismissed and rated items.",
        ),
    )

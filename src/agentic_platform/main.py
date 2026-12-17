from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from agentic_sdk.contracts import ErrorCode, FieldError, error_envelope
from agentic_sdk.validation import pydantic_errors
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api import (
    routes_health,
    routes_items,
    routes_reports,
    routes_runs,
    routes_schedules,
    routes_services,
)
from .db import Database
from .domain.errors import PlatformError
from .settings import Settings
from .web import routes as web_routes

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "web" / "static"


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = Database(app_settings.database_url)
        app.state.db = database
        queue_app = None
        if app_settings.database_url.startswith("postgresql"):
            from .queue import app as queue_app

            await queue_app.open_async()
        try:
            yield
        finally:
            if queue_app is not None:
                await queue_app.close_async()
            await database.dispose()

    app = FastAPI(
        title="Agentic Platform",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if app_settings.enable_docs else None,
        redoc_url=None,
    )
    app.state.settings = app_settings
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    def error_response(
        request: Request,
        status_code: int,
        code: ErrorCode | str,
        message: str,
        *,
        retryable: bool = False,
        details: list[FieldError] | None = None,
        headers: dict[str, str] | None = None,
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None) or str(uuid4())
        all_headers = {"X-Request-ID": request_id}
        if headers:
            all_headers.update(headers)
        return JSONResponse(
            status_code=status_code,
            content=error_envelope(
                request_id=request_id,
                code=code,
                message=message,
                retryable=retryable,
                details=details,
            ),
            headers=all_headers,
        )

    @app.exception_handler(PlatformError)
    async def platform_error_handler(request: Request, exc: PlatformError) -> JSONResponse:
        return error_response(
            request,
            exc.status_code,
            exc.code,
            exc.message,
            retryable=exc.retryable,
            details=exc.details,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return error_response(
            request,
            422,
            ErrorCode.INVALID_REQUEST,
            "request body or parameters do not match the contract",
            details=pydantic_errors(exc),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code_map = {
            401: ErrorCode.UNAUTHORIZED,
            403: ErrorCode.FORBIDDEN,
            404: ErrorCode.NOT_FOUND,
        }
        code = code_map.get(exc.status_code, ErrorCode.INVALID_REQUEST)
        return error_response(
            request,
            exc.status_code,
            code,
            str(exc.detail),
            headers=dict(exc.headers or {}),
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None) or str(uuid4())
        logger.exception("unhandled platform error", extra={"request_id": request_id})
        return error_response(
            request,
            500,
            ErrorCode.INTERNAL_ERROR,
            "unexpected internal error",
            retryable=True,
        )

    app.include_router(routes_health.router)
    app.include_router(routes_services.router)
    app.include_router(routes_runs.router)
    app.include_router(routes_schedules.router)
    app.include_router(routes_reports.router)
    app.include_router(routes_items.router)
    app.include_router(web_routes.router)

    return app


app = create_app()

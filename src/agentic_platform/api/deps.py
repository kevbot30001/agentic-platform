from __future__ import annotations

from agentic_sdk.contracts import ErrorCode
from fastapi import Request

from ..domain.errors import PlatformError
from ..settings import Settings
from .schemas import AuthenticatedUser


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def require_user(request: Request) -> AuthenticatedUser:
    """Fail closed until OIDC/session authentication is wired in.

    An explicit development-only mode exists for local scaffolding and tests.
    """
    settings: Settings = get_settings(request)
    if settings.auth_disabled_for_local_dev:
        return AuthenticatedUser(
            id="00000000-0000-0000-0000-000000000000",
            subject="local-development",
            display_name="Local development user",
        )
    raise PlatformError(
        401,
        ErrorCode.UNAUTHORIZED,
        (
            "Authentication is required. OIDC and persistent session support are "
            "scaffolded but not implemented yet."
        ),
        headers={"WWW-Authenticate": "Bearer"},
    )

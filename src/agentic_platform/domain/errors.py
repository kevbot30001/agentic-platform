from __future__ import annotations

from agentic_sdk.contracts import ErrorCode, FieldError


class PlatformError(Exception):
    def __init__(
        self,
        status_code: int,
        code: ErrorCode | str,
        message: str,
        *,
        retryable: bool = False,
        details: list[FieldError] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code.value if isinstance(code, ErrorCode) else code
        self.message = message
        self.retryable = retryable
        self.details = details or []
        self.headers = headers or {}


def not_implemented(feature: str) -> PlatformError:
    return PlatformError(
        501,
        ErrorCode.NOT_IMPLEMENTED,
        f"{feature} is scaffolded but not implemented yet.",
        retryable=False,
    )

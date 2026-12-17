from __future__ import annotations

from fastapi.testclient import TestClient

from agentic_platform.main import create_app
from agentic_platform.settings import Settings


def make_test_settings() -> Settings:
    return Settings(
        environment="test",
        database_url="sqlite+aiosqlite:///:memory:",
        auth_mode="disabled-local",
        enable_docs=True,
    )


def make_client(settings: Settings | None = None) -> TestClient:
    return TestClient(create_app(settings or make_test_settings()))

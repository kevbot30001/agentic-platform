from __future__ import annotations

from agentic_platform.settings import Settings
from conftest import make_client


def test_live_and_ready_endpoints():
    with make_client() as client:
        live = client.get("/health/live")
        assert live.status_code == 200
        assert live.json() == {"status": "ok"}

        ready = client.get("/health/ready")
        assert ready.status_code == 200
        assert ready.json() == {"status": "ready"}


def test_ready_returns_503_when_database_is_unavailable(tmp_path):
    missing_dir = tmp_path / "does-not-exist"
    settings = Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{missing_dir / 'platform.db'}",
        auth_mode="disabled-local",
    )
    with make_client(settings) as client:
        ready = client.get("/health/ready")
        assert ready.status_code == 503
        assert ready.json() == {"status": "not_ready"}


def test_dashboard_renders_mobile_shell_when_local_auth_is_disabled():
    with make_client() as client:
        response = client.get("/")
        assert response.status_code == 200
        html = response.text
        assert 'name="viewport"' in html
        assert "/static/app.css" in html
        assert "Agentic platform foundation" in html
        assert 'href="/reports"' in html


def test_placeholder_pages_render():
    with make_client() as client:
        for path in ["/services", "/runs", "/schedules", "/settings", "/saved"]:
            response = client.get(path)
            assert response.status_code == 200, path
            assert "Planned section" in response.text


def test_login_page_is_public_and_explains_auth_status():
    settings = Settings(
        environment="test",
        database_url="sqlite+aiosqlite:///:memory:",
        auth_mode="oidc",
    )
    with make_client(settings) as client:
        response = client.get("/login")
        assert response.status_code == 200
        assert "Authentication is required by default" in response.text
        assert client.get("/reports").status_code == 401

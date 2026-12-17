from __future__ import annotations

from agentic_platform.main import create_app
from agentic_platform.settings import Settings
from conftest import make_client, make_test_settings

REQUIRED_OPERATIONS = {
    ("/health/live", "get"),
    ("/health/ready", "get"),
    ("/api/v1/services", "get"),
    ("/api/v1/services/{service_id}/config", "get"),
    ("/api/v1/services/{service_id}/config", "put"),
    ("/api/v1/services/{service_id}/runs", "post"),
    ("/api/v1/runs/{run_id}", "get"),
    ("/api/v1/runs/{run_id}/cancel", "post"),
    ("/api/v1/schedules", "get"),
    ("/api/v1/schedules", "post"),
    ("/api/v1/schedules/{schedule_id}", "get"),
    ("/api/v1/schedules/{schedule_id}", "put"),
    ("/api/v1/schedules/{schedule_id}", "delete"),
    ("/api/v1/schedules/{schedule_id}/pause", "post"),
    ("/api/v1/schedules/{schedule_id}/resume", "post"),
    ("/api/v1/reports", "get"),
    ("/api/v1/reports/{report_id}", "get"),
    ("/api/v1/items/{item_id}/feedback", "post"),
}


def test_openapi_exposes_required_contract_operations():
    schema = create_app(make_test_settings()).openapi()
    available = {
        (path, method)
        for path, methods in schema["paths"].items()
        for method in methods
        if method != "parameters"
    }
    assert REQUIRED_OPERATIONS <= available


def test_unauthenticated_requests_are_rejected_by_default():
    settings = Settings(
        environment="test",
        database_url="sqlite+aiosqlite:///:memory:",
        auth_mode="oidc",
    )
    with make_client(settings) as client:
        health = client.get("/health/live")
        assert health.status_code == 200

        response = client.get("/api/v1/services", headers={"X-Request-ID": "request-auth-test"})
        assert response.status_code == 401
        assert response.headers["X-Request-ID"] == "request-auth-test"
        error = response.json()["error"]
        assert error["code"] == "unauthorized"
        assert error["retryable"] is False
        assert error["request_id"] == "request-auth-test"


def test_unimplemented_domain_routes_return_standard_error_envelope():
    with make_client() as client:
        response = client.get("/api/v1/services")
        assert response.status_code == 501
        assert response.headers["X-Request-ID"]
        error = response.json()["error"]
        assert error["code"] == "not_implemented"
        assert error["retryable"] is False
        assert error["request_id"] == response.headers["X-Request-ID"]
        assert error["details"] == []


def test_domain_routes_validate_requests_before_database_access():
    with make_client() as client:
        invalid = client.put(
            "/api/v1/services/dummy-agent/config",
            json={"expected_revision": -1, "config": {}},
        )
        assert invalid.status_code == 422
        error = invalid.json()["error"]
        assert error["code"] == "invalid_request"
        assert any("expected_revision" in d["field"] for d in error["details"])


def test_unknown_route_uses_error_envelope():
    with make_client() as client:
        response = client.get("/api/v1/does-not-exist")
        assert response.status_code == 404
        body = response.json()["error"]
        assert body["code"] == "not_found"
        assert body["request_id"] == response.headers["X-Request-ID"]

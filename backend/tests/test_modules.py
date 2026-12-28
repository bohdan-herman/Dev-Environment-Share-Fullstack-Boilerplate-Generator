"""Testy modulární struktury a logování požadavků."""

import logging

import pytest
from fastapi.testclient import TestClient

from app.api import MODULE_ROUTERS


def test_every_module_has_its_own_router() -> None:
    prefixes = {router.prefix for router in MODULE_ROUTERS}

    assert prefixes == {
        "/health",
        "/auth",
        "/auth/oauth",
        "/users",
        "/projects",
        "/github",
        "/ai",
        "/projects/{project_id}/analyses",
        "/projects/{project_id}/config",
        "/projects/{project_id}/run-package",
    }


def test_module_routers_are_mounted_under_api_prefix(client: TestClient) -> None:
    schema = client.get("/api/openapi.json").json()

    assert "/api/health" in schema["paths"]
    assert "/api/health/db" in schema["paths"]
    assert all(path.startswith("/api/") for path in schema["paths"])


def test_requests_are_logged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="app.requests"):
        client.get("/api/health")
        client.get("/api/neexistuje")

    assert "GET /api/health -> 200" in caplog.text
    assert "GET /api/neexistuje -> 404" in caplog.text

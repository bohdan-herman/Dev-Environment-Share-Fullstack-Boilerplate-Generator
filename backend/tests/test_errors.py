"""Testy jednotného formátu chyb."""

import logging
from collections.abc import Iterator

import pytest
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    UnauthorizedError,
)
from app.main import create_app


class Item(BaseModel):
    name: str = Field(min_length=3)
    count: int


def build_test_router() -> APIRouter:
    """Pomocné endpointy, které vyvolají různé druhy chyb."""
    router = APIRouter(prefix="/_test")

    @router.post("/items")
    def create_item(item: Item) -> Item:
        return item

    @router.get("/not-found")
    def not_found() -> None:
        raise NotFoundError("Projekt nebyl nalezen.", details={"id": "123"})

    @router.get("/custom")
    def custom() -> None:
        raise AppError("Vlastní chyba.", code="custom_error")

    @router.get("/http-exception")
    def http_exception() -> None:
        raise HTTPException(status_code=403, detail="Přístup odepřen.")

    @router.get("/crash")
    def crash() -> None:
        raise RuntimeError("tajná interní informace")

    return router


@pytest.fixture
def error_client(settings: Settings) -> Iterator[TestClient]:
    app: FastAPI = create_app(settings)
    app.include_router(build_test_router(), prefix=settings.api_prefix)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def assert_error_format(body: dict, code: str) -> None:
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str)
    assert body["error"]["message"]


def test_unknown_endpoint_returns_unified_404(error_client: TestClient) -> None:
    response = error_client.get("/api/neexistuje")

    assert response.status_code == 404
    assert_error_format(response.json(), "not_found")


def test_wrong_method_returns_unified_405(error_client: TestClient) -> None:
    response = error_client.delete("/api/health")

    assert response.status_code == 405
    assert_error_format(response.json(), "method_not_allowed")
    assert "allow" in response.headers


def test_validation_error_lists_invalid_fields(error_client: TestClient) -> None:
    response = error_client.post("/api/_test/items", json={"name": "ab"})

    assert response.status_code == 422
    body = response.json()
    assert_error_format(body, "validation_error")
    fields = {detail["field"] for detail in body["error"]["details"]}
    assert fields == {"body.name", "body.count"}


def test_invalid_json_returns_validation_error(error_client: TestClient) -> None:
    response = error_client.post(
        "/api/_test/items", content="{neplatny json", headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 422
    assert_error_format(response.json(), "validation_error")


def test_app_error_keeps_message_and_details(error_client: TestClient) -> None:
    response = error_client.get("/api/_test/not-found")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "Projekt nebyl nalezen.",
            "details": {"id": "123"},
        }
    }


def test_app_error_with_custom_code(error_client: TestClient) -> None:
    response = error_client.get("/api/_test/custom")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "custom_error"


def test_http_exception_uses_its_detail_as_message(error_client: TestClient) -> None:
    response = error_client.get("/api/_test/http-exception")

    assert response.status_code == 403
    assert_error_format(response.json(), "forbidden")
    assert response.json()["error"]["message"] == "Přístup odepřen."


def test_unhandled_error_hides_internal_details(
    error_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.ERROR, logger="app.errors"):
        response = error_client.get("/api/_test/crash")

    assert response.status_code == 500
    assert_error_format(response.json(), "internal_error")
    assert "tajná" not in response.text
    # Do logu se chyba zapsat musí, aby šla dohledat.
    assert "tajná interní informace" in caplog.text


@pytest.mark.parametrize(
    ("error_class", "status_code", "code"),
    [
        (NotFoundError, 404, "not_found"),
        (ConflictError, 409, "conflict"),
        (UnauthorizedError, 401, "unauthorized"),
        (ForbiddenError, 403, "forbidden"),
        (ServiceUnavailableError, 503, "service_unavailable"),
    ],
)
def test_error_classes_have_correct_defaults(
    error_class: type[AppError], status_code: int, code: str
) -> None:
    error = error_class()

    assert error.status_code == status_code
    assert error.code == code
    assert error.message

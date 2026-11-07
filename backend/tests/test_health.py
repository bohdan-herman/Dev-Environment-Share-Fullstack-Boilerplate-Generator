"""Testy health endpointu a základního nastavení aplikace."""

from fastapi.testclient import TestClient


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_unknown_endpoint_returns_404(client: TestClient) -> None:
    response = client.get("/api/neexistuje")

    assert response.status_code == 404


def test_api_docs_are_available(client: TestClient) -> None:
    assert client.get("/api/docs").status_code == 200

    schema = client.get("/api/openapi.json").json()
    assert "/api/health" in schema["paths"]


def test_cors_allows_frontend_origin(client: TestClient) -> None:
    response = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_rejects_unknown_origin(client: TestClient) -> None:
    response = client.options(
        "/api/health",
        headers={
            "Origin": "https://cizi-web.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert "access-control-allow-origin" not in response.headers

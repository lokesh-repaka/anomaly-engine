from unittest.mock import patch

from fastapi.testclient import TestClient


def test_health_check_healthy(client: TestClient) -> None:
    """Verifies that /health returns 200 OK and connected status when database is reachable."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
    assert data["environment"] == "test"
    assert "version" in data


def test_health_check_unhealthy(client: TestClient) -> None:
    """Verifies that /health returns 503 Service Unavailable when database check fails."""
    with patch("src.api.health.check_database_connection", return_value=False):
        response = client.get("/health")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "unhealthy"
        assert data["database"] == "disconnected"


def test_request_id_generated_and_propagated(client: TestClient) -> None:
    """Verifies that X-Request-ID header is automatically generated and returned in headers."""
    response = client.get("/health")
    assert response.status_code == 200
    assert "x-request-id" in response.headers
    assert len(response.headers["x-request-id"]) > 0


def test_custom_request_id_preserved(client: TestClient) -> None:
    """Verifies that a client-provided X-Request-ID is echoed back in the response headers."""
    custom_id = "test-correlation-id-12345"
    response = client.get("/health", headers={"X-Request-ID": custom_id})
    assert response.status_code == 200
    assert response.headers["x-request-id"] == custom_id


def test_rfc7807_not_found(client: TestClient) -> None:
    """Verifies that requesting a nonexistent endpoint returns RFC 7807 problem details."""
    response = client.get("/nonexistent-endpoint-xyz")
    assert response.status_code == 404
    assert response.headers.get("content-type") == "application/problem+json"
    data = response.json()
    assert data["status"] == 404
    assert "detail" in data
    assert "type" in data
    assert "instance" in data

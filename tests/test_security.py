from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from src.config import get_settings
from src.core.rate_limit import rate_limiter
from src.core.security import hash_api_key

if TYPE_CHECKING:
    import pytest
    from fastapi.testclient import TestClient


def test_hash_api_key_deterministic() -> None:
    raw = "my-secret-key-123"
    h1 = hash_api_key(raw)
    h2 = hash_api_key(raw)
    assert h1 == h2
    assert len(h1) == 64  # SHA-256 hex length
    assert h1 != hash_api_key("different-key")


def test_health_and_docs_exempt_from_auth(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "API_AUTH_ENABLED", True)

    # Health check should be 200 even with auth enabled
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "healthy"

    # OpenAPI schema should be accessible
    schema_resp = client.get("/openapi.json")
    assert schema_resp.status_code == 200


def test_api_auth_enforcement_when_enabled(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "API_AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "API_KEYS", "prod-secret-key-999,test-key-001")

    # 1. Missing API Key -> 401 Unauthorized
    resp_missing = client.get("/api/v1/rules")
    assert resp_missing.status_code == 401
    assert resp_missing.headers["content-type"] == "application/problem+json"
    body_missing = resp_missing.json()
    assert body_missing["status"] == 401
    assert body_missing["code"] == "MISSING_API_KEY"
    assert "request_id" in body_missing

    # 2. Invalid API Key -> 401 Unauthorized
    resp_invalid = client.get("/api/v1/rules", headers={"X-API-Key": "wrong-bogus-key"})
    assert resp_invalid.status_code == 401
    body_invalid = resp_invalid.json()
    assert body_invalid["status"] == 401
    assert body_invalid["code"] == "INVALID_API_KEY"

    # 3. Valid API Key -> 200 OK
    resp_valid = client.get("/api/v1/rules", headers={"X-API-Key": "prod-secret-key-999"})
    assert resp_valid.status_code == 200


def test_rate_limiting_enforcement_and_retry_after(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:

    settings = get_settings()
    rate_limiter.reset()

    # Configure a tiny rate limit for test
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_TRANSACTIONS_PER_MINUTE", 2)

    headers = {"X-API-Key": f"test-client-{uuid.uuid4().hex[:6]}"}

    # First request: OK
    r1 = client.get("/api/v1/transactions", headers=headers)
    assert r1.status_code == 200

    # Second request: OK
    r2 = client.get("/api/v1/transactions", headers=headers)
    assert r2.status_code == 200

    # Third request: 429 Too Many Requests
    r3 = client.get("/api/v1/transactions", headers=headers)
    assert r3.status_code == 429
    assert r3.headers["content-type"] == "application/problem+json"
    assert "Retry-After" in r3.headers
    retry_after = int(r3.headers["Retry-After"])
    assert retry_after >= 1

    body = r3.json()
    assert body["status"] == 429
    assert body["code"] == "TOO_MANY_REQUESTS"
    assert "INGESTION" in body["detail"]

    # Health check is unlimited and should still succeed
    health_resp = client.get("/health", headers=headers)
    assert health_resp.status_code == 200

    # Reset restores limit
    rate_limiter.reset()
    r4 = client.get("/api/v1/transactions", headers=headers)
    assert r4.status_code == 200

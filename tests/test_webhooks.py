from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from src.core.constants import RuleType
from src.services.webhook_service import WebhookService


def test_hmac_sha256_signing_and_verification() -> None:
    """Verifies cryptographic HMAC-SHA256 signature generation and constant-time verification."""
    secret = "super-secret-enterprise-key-12345"
    payload = b'{"event":"anomaly.critical","amount":10000.0}'

    sig = WebhookService.sign_payload(payload, secret)
    assert isinstance(sig, str)
    assert len(sig) == 64  # SHA-256 hex digest length

    # Valid signature verifies
    assert WebhookService.verify_signature(payload, secret, sig) is True

    # Tampered payload fails
    tampered = b'{"event":"anomaly.critical","amount":99999.0}'
    assert WebhookService.verify_signature(tampered, secret, sig) is False

    # Wrong secret fails
    assert WebhookService.verify_signature(payload, "wrong-key", sig) is False


def test_webhook_crud_lifecycle(client: TestClient) -> None:
    """Tests full CRUD lifecycle for webhook subscriptions."""
    # 1. Create subscription
    create_payload = {
        "url": "https://hooks.slack.com/services/T00/B00/XXXX",
        "description": "Compliance Slack Channel Alert",
        "event_types": ["anomaly.critical"],
    }
    r_create = client.post("/api/v1/webhooks", json=create_payload)
    assert r_create.status_code == 201
    data = r_create.json()
    webhook_id = data["id"]
    assert data["url"] == "https://hooks.slack.com/services/T00/B00/XXXX"
    assert data["is_active"] is True
    assert data["failure_count"] == 0
    assert data["description"] == "Compliance Slack Channel Alert"

    # 2. List subscriptions
    r_list = client.post(
        "/api/v1/webhooks",
        json={
            "url": "https://api.pagerduty.com/webhooks",
            "description": "PagerDuty High Priority",
        },
    )
    assert r_list.status_code == 201

    r_all = client.get("/api/v1/webhooks")
    assert r_all.status_code == 200
    items = r_all.json()
    assert len(items) >= 2
    assert any(i["id"] == webhook_id for i in items)

    # 3. Get subscription
    r_get = client.get(f"/api/v1/webhooks/{webhook_id}")
    assert r_get.status_code == 200
    assert r_get.json()["id"] == webhook_id

    # 4. Update subscription (deactivate)
    r_update = client.patch(
        f"/api/v1/webhooks/{webhook_id}",
        json={"is_active": False, "description": "Temporarily disabled"},
    )
    assert r_update.status_code == 200
    assert r_update.json()["is_active"] is False
    assert r_update.json()["description"] == "Temporarily disabled"

    # 5. Delete subscription
    r_delete = client.delete(f"/api/v1/webhooks/{webhook_id}")
    assert r_delete.status_code == 204

    # 6. Verify 404 after deletion
    r_post_del = client.get(f"/api/v1/webhooks/{webhook_id}")
    assert r_post_del.status_code == 404
    assert r_post_del.headers["content-type"].startswith("application/problem+json")


def test_invalid_webhook_url_rejected(client: TestClient) -> None:
    """Verifies 422 Unprocessable Entity when registering invalid URLs."""
    r = client.post("/api/v1/webhooks", json={"url": "not-a-valid-url"})
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_webhook_test_ping_endpoint(client: TestClient) -> None:
    """Verifies POST /api/v1/webhooks/{id}/test dispatches signed ping."""
    r_sub = client.post(
        "/api/v1/webhooks",
        json={"url": "https://webhook.site/mock-test-ping"},
    )
    webhook_id = r_sub.json()["id"]

    mock_resp = httpx.Response(status_code=200, request=httpx.Request("POST", "https://mock"))
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_resp

        r_test = client.post(f"/api/v1/webhooks/{webhook_id}/test")
        assert r_test.status_code == 200
        test_data = r_test.json()
        assert test_data["success"] is True
        assert test_data["status_code"] == 200
        assert "Delivered successfully" in test_data["message"]
        assert mock_post.called

        # Verify headers included HMAC signature
        call_kwargs = mock_post.call_args[1]
        headers = call_kwargs["headers"]
        assert "X-Signature-SHA256" in headers
        assert headers["X-Event-Type"] == "ping"


@pytest.mark.asyncio
async def test_critical_anomaly_dispatches_webhook(client: TestClient) -> None:
    """Verifies ingestion of a CRITICAL anomaly triggers background webhook notification."""
    # 1. Register critical threshold rule
    rule_res = client.post(
        "/api/v1/rules",
        json={
            "name": f"Critical Outlier Rule ${uuid.uuid4().hex[:4]}",
            "rule_type": RuleType.THRESHOLD.value,
            "severity": "CRITICAL",
            "parameters": {"max_amount": 10000.0},
            "is_active": True,
        },
    )
    assert rule_res.status_code == 201

    # 2. Register webhook
    webhook_res = client.post(
        "/api/v1/webhooks",
        json={
            "url": "https://security.example.com/alerts",
            "event_types": ["anomaly.critical"],
        },
    )
    assert webhook_res.status_code == 201

    mock_resp = httpx.Response(status_code=200, request=httpx.Request("POST", "https://mock"))
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_resp

        # 3. Ingest transaction that triggers CRITICAL anomaly
        from datetime import UTC, datetime

        txn_payload = {
            "transaction_ref": f"TXN-CRIT-WEBHOOK-{uuid.uuid4().hex[:6]}",
            "account_id": "ACC-SECURITY-01",
            "amount": 250000.0,
            "currency": "USD",
            "category": "WIRE",
            "occurred_at": datetime.now(UTC).isoformat(),
        }
        r_txn = client.post("/api/v1/transactions", json=txn_payload)
        assert r_txn.status_code == 201

        # Background tasks execute in TestClient context
        assert mock_post.called
        call_kwargs = mock_post.call_args[1]
        headers = call_kwargs["headers"]
        assert headers["X-Event-Type"] == "anomaly.critical"
        assert "X-Signature-SHA256" in headers

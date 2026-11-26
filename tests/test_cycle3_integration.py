from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from src.core.constants import ClauseType, RuleType
from src.services.webhook_service import WebhookService


@pytest.mark.asyncio
async def test_cycle3_complete_enterprise_lifecycle(client: TestClient) -> None:
    """End-to-End Enterprise Journey across Cycle 3 features:

    1. Contract Registration (FR-402)
    2. Rule Configuration (FR-201)
    3. Webhook Subscription & HMAC Signing (Phase 5)
    4. Multi-Tier Ingestion & Compound Anomaly Detection (FR-101, FR-301, FR-402)
    5. Two-Tier LLM Explainability & Signature Caching (FR-601, FR-602)
    6. Historical Batch Re-Evaluation with Deduplication (FR-802)
    7. Asynchronous Webhook Alert Dispatch on Critical Severity
    8. Analyst Triage & Rule Precision Recalculation (FR-501, FR-502)
    """
    now = datetime.now(UTC)
    vendor_id = f"Acme-Enterprise-{uuid.uuid4().hex[:4]}"
    account_id = f"CORP-ACC-{uuid.uuid4().hex[:4]}"

    # ──────────────────────────────────────────────────────────────────────────
    # Step 1: Contract Registration (FR-402)
    # ──────────────────────────────────────────────────────────────────────────
    contract_payload = {
        "name": f"Global Vendor SLA {uuid.uuid4().hex[:4]}",
        "vendor_id": vendor_id,
        "effective_from": (now - timedelta(days=60)).isoformat(),
        "effective_to": (now + timedelta(days=60)).isoformat(),
        "is_active": True,
        "clauses": [
            {
                "clause_type": ClauseType.MAX_AMOUNT.value,
                "parameter_name": "max_transaction_amount",
                "parameter_value": 5000.0,
                "severity": "HIGH",
            }
        ],
    }
    r_contract = client.post("/api/v1/contracts", json=contract_payload)
    assert r_contract.status_code == 201
    contract_id = r_contract.json()["id"]
    assert contract_id is not None

    # ──────────────────────────────────────────────────────────────────────────
    # Step 2: Rule Configuration (FR-201)
    # ──────────────────────────────────────────────────────────────────────────
    rule_payload = {
        "name": f"Critical Wire Ceiling ${uuid.uuid4().hex[:4]}",
        "rule_type": RuleType.THRESHOLD.value,
        "severity": "CRITICAL",
        "parameters": {"max_amount": 20000.0},
        "is_active": True,
    }
    r_rule = client.post("/api/v1/rules", json=rule_payload)
    assert r_rule.status_code == 201
    rule_id = r_rule.json()["id"]

    # ──────────────────────────────────────────────────────────────────────────
    # Step 3: Webhook Subscription (Phase 5)
    # ──────────────────────────────────────────────────────────────────────────
    webhook_secret = f"secret-key-{uuid.uuid4().hex}"
    webhook_payload = {
        "url": "https://security-center.example.com/alerts/critical",
        "secret": webhook_secret,
        "description": "SOC Critical Alerts Webhook",
        "event_types": ["anomaly.critical"],
    }
    r_webhook = client.post("/api/v1/webhooks", json=webhook_payload)
    assert r_webhook.status_code == 201
    webhook_id = r_webhook.json()["id"]
    assert webhook_id is not None

    # ──────────────────────────────────────────────────────────────────────────
    # Step 4: Multi-Tier Ingestion & Compound Anomaly Detection
    # ──────────────────────────────────────────────────────────────────────────
    # Mock httpx post so background webhook deliveries succeed in test context
    mock_resp = httpx.Response(status_code=200, request=httpx.Request("POST", "https://mock"))
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_resp

        # 4a. Ingest transaction violating Contract MAX_AMOUNT (amount: 6,500 > 5,000)
        t1_payload = {
            "transaction_ref": f"TXN-INT-CONTRACT-{uuid.uuid4().hex[:6]}",
            "account_id": account_id,
            "amount": 6500.0,
            "currency": "USD",
            "category": "HARDWARE",
            "merchant_name": vendor_id,
            "occurred_at": (now - timedelta(days=10)).isoformat(),
        }
        r_t1 = client.post("/api/v1/transactions", json=t1_payload)
        assert r_t1.status_code == 201
        t1_data = r_t1.json()
        assert len(t1_data["anomalies"]) >= 1
        contract_anomaly_id = t1_data["anomalies"][0]["id"]

        # 4b. Ingest transaction triggering CRITICAL Threshold Rule (amount: 50,000 > 20,000)
        t2_payload = {
            "transaction_ref": f"TXN-INT-CRIT-{uuid.uuid4().hex[:6]}",
            "account_id": account_id,
            "amount": 50000.0,
            "currency": "USD",
            "category": "WIRE",
            "occurred_at": (now - timedelta(days=5)).isoformat(),
        }
        r_t2 = client.post("/api/v1/transactions", json=t2_payload)
        assert r_t2.status_code == 201
        t2_data = r_t2.json()
        assert len(t2_data["anomalies"]) >= 1
        critical_anomaly = next(a for a in t2_data["anomalies"] if a["severity"] == "CRITICAL")
        critical_anomaly_id = critical_anomaly["id"]

        # Verify background webhook delivery occurred for CRITICAL anomaly
        assert mock_post.called
        last_call_kwargs = mock_post.call_args[1]
        delivery_headers = last_call_kwargs["headers"]
        assert delivery_headers["X-Event-Type"] == "anomaly.critical"
        assert "X-Signature-SHA256" in delivery_headers

        # Verify HMAC signature validity
        sent_body = last_call_kwargs["content"]
        assert WebhookService.verify_signature(
            sent_body, webhook_secret, delivery_headers["X-Signature-SHA256"]
        )

    # ──────────────────────────────────────────────────────────────────────────
    # Step 5: Two-Tier LLM Explainability & Caching (FR-601, FR-602)
    # ──────────────────────────────────────────────────────────────────────────
    # 5a. Verify background task automatically generated explanation for CRITICAL anomaly
    r_crit_exp = client.get(f"/api/v1/anomalies/{critical_anomaly_id}/explanation")
    assert r_crit_exp.status_code == 200
    crit_exp_data = r_crit_exp.json()
    assert crit_exp_data["anomaly_id"] == critical_anomaly_id
    assert len(crit_exp_data["explanation_text"]) > 10
    assert crit_exp_data["risk_assessment"] in ("CRITICAL", "HIGH", "MEDIUM", "LOW")
    assert crit_exp_data["recommended_action"]

    # 5b. Generate on-demand explanation for contract anomaly (HIGH severity, not auto-generated)
    r_exp1 = client.post(
        f"/api/v1/anomalies/{contract_anomaly_id}/explain",
        json={"force_regenerate": False},
    )
    assert r_exp1.status_code == 200
    exp1_data = r_exp1.json()
    assert exp1_data["anomaly_id"] == contract_anomaly_id
    assert exp1_data["cached"] is False
    assert len(exp1_data["explanation_text"]) > 10

    # 5c. Repeat explanation request returns cache hit
    r_exp2 = client.post(
        f"/api/v1/anomalies/{contract_anomaly_id}/explain",
        json={"force_regenerate": False},
    )
    assert r_exp2.status_code == 200
    exp2_data = r_exp2.json()
    assert exp2_data["cached"] is True
    assert exp2_data["explanation_text"] == exp1_data["explanation_text"]

    # 5d. Retrieve anomaly detail with nested explanation
    r_detail = client.get(f"/api/v1/anomalies/{contract_anomaly_id}")
    assert r_detail.status_code == 200
    detail_data = r_detail.json()
    assert detail_data["explanation"] is not None
    assert detail_data["explanation"]["explanation_text"] == exp1_data["explanation_text"]

    # ──────────────────────────────────────────────────────────────────────────
    # Step 6: Historical Batch Re-Evaluation with Deduplication (FR-802)
    # ──────────────────────────────────────────────────────────────────────────
    # 6a. Ingest a baseline transaction that passed initial checks (amount: 3,000)
    t3_payload = {
        "transaction_ref": f"TXN-INT-HIST-{uuid.uuid4().hex[:6]}",
        "account_id": account_id,
        "amount": 3000.0,
        "currency": "USD",
        "category": "TRAVEL",
        "occurred_at": (now - timedelta(days=3)).isoformat(),
    }
    r_t3 = client.post("/api/v1/transactions", json=t3_payload)
    assert r_t3.status_code == 201

    # 6b. Create a new strict travel rule (max_amount: 2,500)
    travel_rule_payload = {
        "name": f"Travel Ceiling ${uuid.uuid4().hex[:4]}",
        "rule_type": RuleType.THRESHOLD.value,
        "severity": "HIGH",
        "parameters": {"max_amount": 2500.0},
        "is_active": True,
    }
    r_travel_rule = client.post("/api/v1/rules", json=travel_rule_payload)
    assert r_travel_rule.status_code == 201
    travel_rule_id = r_travel_rule.json()["id"]

    # 6c. Trigger batch re-evaluation for travel rule
    r_reeval1 = client.post(
        "/api/v1/detection/re-evaluate",
        json={
            "rule_ids": [travel_rule_id],
            "lookback_days": 15,
            "dry_run": False,
        },
    )
    assert r_reeval1.status_code == 200
    reeval1_data = r_reeval1.json()
    assert reeval1_data["transactions_scanned"] >= 1
    assert reeval1_data["anomalies_flagged"] >= 1
    assert reeval1_data["anomalies_persisted"] >= 1
    assert reeval1_data["duplicates_skipped"] == 0

    # 6d. Re-run re-evaluation: verify strict deduplication invariant (0 persisted)
    r_reeval2 = client.post(
        "/api/v1/detection/re-evaluate",
        json={
            "rule_ids": [travel_rule_id],
            "lookback_days": 15,
            "dry_run": False,
        },
    )
    assert r_reeval2.status_code == 200
    reeval2_data = r_reeval2.json()
    assert reeval2_data["duplicates_skipped"] >= 1
    assert reeval2_data["anomalies_persisted"] == 0

    # ──────────────────────────────────────────────────────────────────────────
    # Step 7: Analyst Triage Lifecycle & Rule Precision Recalculation
    # ──────────────────────────────────────────────────────────────────────────
    # 7a. Triage the contract anomaly as CONFIRMED
    triage_payload = {
        "decision": "CONFIRMED",
        "reviewer": "compliance-officer-42",
        "notes": "Confirmed unauthorized vendor invoice excess over contractual SLA ceiling.",
    }
    r_triage = client.patch(f"/api/v1/anomalies/{contract_anomaly_id}/triage", json=triage_payload)
    assert r_triage.status_code == 200
    assert r_triage.json()["status"] == "CONFIRMED"

    # 7b. Verify rule precision statistics for critical wire rule
    r_stats = client.get(f"/api/v1/rules/{rule_id}/stats")
    assert r_stats.status_code == 200
    stats_data = r_stats.json()
    assert stats_data["rule_id"] == rule_id
    assert stats_data["total_triggered"] >= 1

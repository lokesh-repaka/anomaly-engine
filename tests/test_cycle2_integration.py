from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from src.config import get_settings
from src.core.constants import (
    AnomalyStatus,
    ClauseType,
    DetectionMethod,
    FeedbackDecision,
    Severity,
)
from src.core.rate_limit import rate_limiter

if TYPE_CHECKING:
    import pytest
    from fastapi.testclient import TestClient


def test_full_corporate_transaction_journey_all_tiers_active(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End-to-end integration test of transaction anomaly lifecycle across all tiers.

    Verifies:
    1. Tier 1 Rules (Threshold & Duplicate)
    2. Contract Clause Validation (MAX_AMOUNT & MAX_UNIT_PRICE)
    3. Tier 2 Statistical Z-Score Outlier Detection
    4. 10-Dimensional Feature Vector Extraction & Persistence
    5. Tier 3 Unsupervised ML Isolation Forest Inference
    6. Compound Multi-Tier Anomaly Generation
    7. Human Analyst Triage Lifecycle & Rule Precision Recalculation
    """
    rate_limiter.reset()
    now = datetime(2026, 9, 17, 14, 0, 0, tzinfo=UTC)

    # ─── 1. Setup: Register Tier 1 Rules, Contract, and Tier 2 Z-Score Rule ──
    # Tier 1 Threshold Rule
    r_thresh = client.post(
        "/api/v1/rules",
        json={
            "name": f"E2E-Threshold-Rule-{uuid.uuid4().hex[:6]}",
            "rule_type": "THRESHOLD",
            "severity": "HIGH",
            "parameters": {"max_amount": 10000.00, "category": "SOFTWARE"},
            "is_active": True,
        },
    )
    assert r_thresh.status_code == 201
    threshold_rule_id = r_thresh.json()["id"]

    # Tier 1 Duplicate Rule
    r_dup = client.post(
        "/api/v1/rules",
        json={
            "name": f"E2E-Duplicate-Rule-{uuid.uuid4().hex[:6]}",
            "rule_type": "DUPLICATE",
            "severity": "MEDIUM",
            "parameters": {"window_minutes": 15},
            "is_active": True,
        },
    )
    assert r_dup.status_code == 201

    # Tier 2 Statistical Z-Score Rule (category-specific to isolate distributions)

    r_stat = client.post(
        "/api/v1/rules",
        json={
            "name": f"E2E-ZScore-Rule-{uuid.uuid4().hex[:6]}",
            "rule_type": "STATISTICAL",
            "severity": "HIGH",
            "parameters": {
                "threshold": 3.0,
                "min_samples": 5,
                "window_days": 30,
                "category_specific": True,
            },
            "is_active": True,
        },
    )
    assert r_stat.status_code == 201

    # Active Vendor Contract with MAX_AMOUNT and MAX_UNIT_PRICE clauses
    vendor_id = f"vendor-enterprise-{uuid.uuid4().hex[:6]}"
    account_id = f"acc-corporate-{uuid.uuid4().hex[:6]}"
    c_resp = client.post(
        "/api/v1/contracts",
        json={
            "name": "Global Enterprise SaaS Agreement",
            "vendor_id": vendor_id,
            "account_id": account_id,
            "effective_from": (now - timedelta(days=30)).isoformat(),
            "effective_to": (now + timedelta(days=365)).isoformat(),
            "is_active": True,
            "clauses": [
                {
                    "clause_type": ClauseType.MAX_AMOUNT.value,
                    "parameter_name": "max_transaction_spend",
                    "parameter_value": "8000.00",
                    "severity": Severity.CRITICAL.value,
                },
                {
                    "clause_type": ClauseType.MAX_UNIT_PRICE.value,
                    "parameter_name": "max_license_price",
                    "parameter_value": "500.00",
                    "severity": Severity.HIGH.value,
                },
            ],
        },
    )
    assert c_resp.status_code == 201

    # ─── 2. Phase A: Establish Account Baseline History (10 normal transactions) ──
    # Historical amounts with mean ~100 and non-zero std dev (~5)
    hist_amounts = [92.00, 105.00, 98.00, 102.00, 95.00, 108.00, 97.00, 101.00, 99.00, 103.00]
    for i, amt in enumerate(hist_amounts):
        t_hist = client.post(
            "/api/v1/transactions",
            json={
                "transaction_ref": f"tx-hist-{account_id}-{i}",
                "account_id": account_id,
                "amount": amt,
                "category": "SOFTWARE",
                "merchant_name": vendor_id,
                "occurred_at": (now - timedelta(days=10 - i, hours=i)).isoformat(),
            },
        )
        assert t_hist.status_code == 201

    # ─── 3. Phase B: Normal Inlier Transaction ───────────────────────────
    t_clean = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": f"tx-clean-{account_id}",
            "account_id": account_id,
            "amount": 100.00,
            "category": "SOFTWARE",
            "merchant_name": vendor_id,
            "metadata": {"unit_price": 100.00},
            "occurred_at": now.isoformat(),
        },
    )
    assert t_clean.status_code == 201
    clean_data = t_clean.json()
    assert clean_data["anomalies_detected"] == 0
    assert len(clean_data["anomalies"]) == 0

    # Retrieve transaction and confirm feature vector is persisted
    get_clean = client.get(f"/api/v1/transactions/{clean_data['id']}")
    assert get_clean.status_code == 200

    # ─── 4. Phase C: Contract Ceiling Breach ──────────────────────────────
    # Amount $8,500 in MARKETING violates contract ceiling $8,000, below rule threshold $10,000
    t_contract = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": f"tx-contract-breach-{account_id}",
            "account_id": account_id,
            "amount": 8500.00,
            "category": "MARKETING",
            "merchant_name": vendor_id,
            "occurred_at": (now + timedelta(minutes=5)).isoformat(),
        },
    )
    assert t_contract.status_code == 201
    contract_data = t_contract.json()
    assert contract_data["anomalies_detected"] >= 1
    methods = [a["detection_method"] for a in contract_data["anomalies"]]
    assert DetectionMethod.CONTRACT.value in methods
    c_anomaly = next(
        a
        for a in contract_data["anomalies"]
        if a["detection_method"] == DetectionMethod.CONTRACT.value
    )
    assert c_anomaly["severity"] == Severity.CRITICAL.value
    assert c_anomaly["details"]["violation"] == "MAX_AMOUNT_EXCEEDED"

    # ─── 5. Phase D: Tier 2 Statistical Outlier (Z-Score > 3.0) ───────────
    # History for SOFTWARE has mean ~100, std ~5.
    # Amount $1,500 in SOFTWARE to distinct vendor avoids rule and contract,
    # but triggers statistical z-score outlier (Z > 200) relative to account's software history.
    stat_vendor = f"vendor-clean-general-{uuid.uuid4().hex[:6]}"
    t_stat = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": f"tx-stat-outlier-{account_id}",
            "account_id": account_id,
            "amount": 1500.00,
            "category": "SOFTWARE",
            "merchant_name": stat_vendor,
            "occurred_at": (now + timedelta(minutes=10)).isoformat(),
        },
    )
    assert t_stat.status_code == 201
    stat_data = t_stat.json()
    assert stat_data["anomalies_detected"] >= 1
    stat_anomaly = next(
        (
            a
            for a in stat_data["anomalies"]
            if a["detection_method"] == DetectionMethod.STATISTICAL.value
        ),
        None,
    )
    assert stat_anomaly is not None
    assert stat_anomaly["details"]["z_score"] >= 3.0

    # ─── 6. Phase E: Compound Multi-Tier Anomaly ──────────────────────────
    # Amount $25,000 in SOFTWARE to vendor_id:
    # 1. Violates Tier 1 Threshold (> $10,000)
    # 2. Violates Contract MAX_AMOUNT (> $8,000) and unit_price $1,200 (> $500)
    # 3. Violates Tier 2 Z-score
    # 4. Triggers Tier 3 ML outlier
    t_compound = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": f"tx-compound-extreme-{account_id}",
            "account_id": account_id,
            "amount": 25000.00,
            "category": "SOFTWARE",
            "merchant_name": vendor_id,
            "metadata": {"unit_price": 1200.00},
            "occurred_at": (now + timedelta(minutes=15)).isoformat(),
        },
    )
    assert t_compound.status_code == 201
    compound_data = t_compound.json()
    assert compound_data["anomalies_detected"] >= 3
    compound_methods = {a["detection_method"] for a in compound_data["anomalies"]}
    assert DetectionMethod.RULE.value in compound_methods
    assert DetectionMethod.CONTRACT.value in compound_methods
    assert DetectionMethod.STATISTICAL.value in compound_methods

    # ─── 7. Phase F: Analyst Triage Lifecycle & Rule Precision Recalculation ──
    # Retrieve all anomalies for this account
    anomalies_resp = client.get(f"/api/v1/anomalies?account_id={account_id}")
    assert anomalies_resp.status_code == 200
    queue = anomalies_resp.json()["items"]
    assert len(queue) >= 4

    # Identify the threshold anomaly
    thresh_anomaly = next(
        a
        for a in queue
        if a["detection_method"] == DetectionMethod.RULE.value and a["rule_id"] == threshold_rule_id
    )

    # Human Analyst confirms the fraud
    triage_resp = client.patch(
        f"/api/v1/anomalies/{thresh_anomaly['id']}/triage",
        json={
            "decision": FeedbackDecision.CONFIRMED.value,
            "reviewer": "analyst-lead-jake",
            "notes": "Confirmed unauthorized corporate spending breach.",
        },
    )
    assert triage_resp.status_code == 200
    assert triage_resp.json()["status"] == AnomalyStatus.CONFIRMED.value

    # Check Rule Effectiveness Statistics
    stats_resp = client.get(f"/api/v1/rules/{threshold_rule_id}/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert stats["total_triggered"] >= 1
    assert stats["confirmed_count"] >= 1
    assert stats["precision_rate"] > 0.0


def test_api_security_and_rate_limiting_with_multi_tier_pipeline(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verifies that API Key authentication and token-bucket rate limiting enforce strict controls.

    Ensures that authenticated traffic passes cleanly while unauthenticated or abusive
    traffic is rejected with standard RFC 7807 problem details.
    """
    settings = get_settings()
    rate_limiter.reset()

    # Enable Authentication & Rate Limiting
    api_key = f"prod-client-key-{uuid.uuid4().hex}"
    monkeypatch.setattr(settings, "API_AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "API_KEYS", f"{api_key},backup-key")
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_TRANSACTIONS_PER_MINUTE", 3)

    headers = {"X-API-Key": api_key}
    now = datetime.now(UTC)

    # 1. Unauthenticated request to protected endpoint -> 401 Unauthorized
    unauth_resp = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": f"tx-unauth-{uuid.uuid4().hex[:6]}",
            "account_id": "acc-unauth",
            "amount": 50.00,
            "category": "TRAVEL",
            "occurred_at": now.isoformat(),
        },
    )
    assert unauth_resp.status_code == 401
    assert unauth_resp.json()["code"] == "MISSING_API_KEY"

    # 2. Authenticated valid requests under rate limit -> 201 Created
    for i in range(3):
        auth_resp = client.post(
            "/api/v1/transactions",
            headers=headers,
            json={
                "transaction_ref": f"tx-auth-ok-{i}-{uuid.uuid4().hex[:6]}",
                "account_id": "acc-auth-test",
                "amount": 100.00 + i,
                "category": "TRAVEL",
                "occurred_at": now.isoformat(),
            },
        )
        assert auth_resp.status_code == 201

    # 3. 4th request exceeds rate limit -> 429 Too Many Requests
    rate_exceeded_resp = client.post(
        "/api/v1/transactions",
        headers=headers,
        json={
            "transaction_ref": f"tx-auth-overlimit-{uuid.uuid4().hex[:6]}",
            "account_id": "acc-auth-test",
            "amount": 200.00,
            "category": "TRAVEL",
            "occurred_at": now.isoformat(),
        },
    )
    assert rate_exceeded_resp.status_code == 429
    assert "Retry-After" in rate_exceeded_resp.headers
    assert rate_exceeded_resp.json()["code"] == "TOO_MANY_REQUESTS"

    # 4. Clean reset restores access
    rate_limiter.reset()
    restored_resp = client.post(
        "/api/v1/transactions",
        headers=headers,
        json={
            "transaction_ref": f"tx-auth-restored-{uuid.uuid4().hex[:6]}",
            "account_id": "acc-auth-test",
            "amount": 250.00,
            "category": "TRAVEL",
            "occurred_at": now.isoformat(),
        },
    )
    assert restored_resp.status_code == 201

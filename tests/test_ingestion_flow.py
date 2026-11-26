from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient


def test_e2e_threshold_ingestion_flow(client: TestClient) -> None:
    """Task 5.1 / Acceptance Criteria 2 & 4:
    Verifies that ingesting a $15,420.50 transaction against a $10,000 threshold rule
    persists the transaction and triggers the Threshold rule anomaly with exact delta calculations,
    operating within the active multi-tier detection pipeline.
    """
    uid = uuid.uuid4().hex[:6]
    # 1. Register active threshold rule
    rule_resp = client.post(
        "/api/v1/rules",
        json={
            "name": f"High Value Software Spend {uid}",
            "description": "Flags software transactions above $10,000",
            "rule_type": "THRESHOLD",
            "severity": "HIGH",
            "parameters": {"max_amount": 10000.00, "category": f"SOFTWARE_{uid}"},
            "is_active": True,
        },
    )
    assert rule_resp.status_code == 201
    rule_id = rule_resp.json()["id"]

    # 2. Ingest transaction violating threshold
    txn_resp = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": f"TXN-E2E-{uid}",
            "account_id": f"ACC-{uid}",
            "amount": 15420.50,
            "currency": "USD",
            "category": f"SOFTWARE_{uid}",
            "merchant_name": "CloudHosting Inc",
            "metadata": {"ip_address": "192.168.1.1", "country": "US"},
            "occurred_at": "2026-09-16T12:00:00Z",
        },
    )
    assert txn_resp.status_code == 201
    txn_data = txn_resp.json()
    txn_id = txn_data["id"]

    # 3. Verify anomaly response payload contains the target Threshold rule anomaly
    assert txn_data["anomalies_detected"] >= 1

    thresh_anomalies = [a for a in txn_data["anomalies"] if a.get("rule_id") == rule_id]
    assert len(thresh_anomalies) == 1

    anomaly = thresh_anomalies[0]
    anomaly_id = anomaly["id"]
    assert anomaly["rule_id"] == rule_id
    assert anomaly["rule_name"] == f"High Value Software Spend {uid}"
    assert anomaly["severity"] == "HIGH"
    if "confidence" in anomaly:
        assert anomaly["confidence"] == 1.0
    assert anomaly["details"]["threshold"] == 10000.00
    assert anomaly["details"]["actual_amount"] == 15420.50
    assert (anomaly["details"].get("difference") or anomaly["details"].get("delta")) == 5420.50

    # 4. Verify anomaly retrieval with full relational context
    get_anom_resp = client.get(f"/api/v1/anomalies/{anomaly_id}")
    assert get_anom_resp.status_code == 200
    anom_detail = get_anom_resp.json()
    assert anom_detail["id"] == anomaly_id
    assert anom_detail["status"] == "OPEN"
    assert anom_detail["transaction"]["id"] == txn_id
    assert anom_detail["rule"]["id"] == rule_id


def test_e2e_duplicate_ingestion_flow(client: TestClient) -> None:
    """Task 5.1 / Acceptance Criteria 3:
    Verifies that two identical transactions sent within 10 minutes trigger a duplicate
    anomaly on the second transaction with severity MEDIUM.
    """
    uid = uuid.uuid4().hex[:6]
    account_id = f"ACC-DUP-{uid}"
    category = f"CAT-DUP-{uid}"

    # 1. Register active duplicate rule (10 minute sliding window)
    rule_name = f"Duplicate Spend Alert {uid}"
    rule_resp = client.post(
        "/api/v1/rules",
        json={
            "name": rule_name,
            "description": "Detects same amount and category within 10 minutes",
            "rule_type": "DUPLICATE",
            "severity": "MEDIUM",
            "parameters": {"window_minutes": 10},
            "is_active": True,
        },
    )
    assert rule_resp.status_code == 201

    base_time = datetime(2026, 9, 16, 10, 0, 0, tzinfo=UTC)

    # 2. Ingest original transaction (T)
    resp1 = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": f"TXN-DUP-01-{uid}",
            "account_id": account_id,
            "amount": 2500.00,
            "currency": "USD",
            "category": category,
            "merchant_name": "TechStore",
            "occurred_at": base_time.isoformat(),
        },
    )
    assert resp1.status_code == 201
    dup_anomalies_t1 = [a for a in resp1.json()["anomalies"] if a.get("rule_name") == rule_name]
    assert len(dup_anomalies_t1) == 0

    # 3. Ingest duplicate transaction 2 minutes later (T + 2 min)
    dup_time = base_time + timedelta(minutes=2)
    resp2 = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": f"TXN-DUP-02-{uid}",
            "account_id": account_id,
            "amount": 2500.00,
            "currency": "USD",
            "category": category,
            "merchant_name": "TechStore",
            "occurred_at": dup_time.isoformat(),
        },
    )
    assert resp2.status_code == 201
    data2 = resp2.json()
    assert data2["anomalies_detected"] >= 1

    dup_anomalies = [a for a in data2["anomalies"] if a.get("rule_name") == rule_name]
    assert len(dup_anomalies) == 1
    dup_anomaly = dup_anomalies[0]
    assert dup_anomaly["severity"] == "MEDIUM"
    assert dup_anomaly["rule_name"] == rule_name
    assert dup_anomaly["details"]["rule_type"] == "DUPLICATE"
    assert dup_anomaly["details"]["matched_transaction_ref"] == f"TXN-DUP-01-{uid}"
    assert dup_anomaly["details"]["window_minutes"] == 10


def test_e2e_frequency_burst_flow(client: TestClient) -> None:
    """Task 5.1 / Acceptance Criteria 5:
    Verifies that sending 6 rapid transactions within 1 minute creates a CRITICAL
    anomaly for the Frequency rule on the 6th transaction.
    """
    uid = uuid.uuid4().hex[:6]
    account_id = f"ACC-VEL-{uid}"
    rule_name = f"Rapid Burst Velocity {uid}"

    # 1. Register active frequency rule (max 5 per 1 minute)
    rule_resp = client.post(
        "/api/v1/rules",
        json={
            "name": rule_name,
            "description": "Flags more than 5 transactions per account within 1 minute",
            "rule_type": "FREQUENCY",
            "severity": "CRITICAL",
            "parameters": {"window_minutes": 1, "max_count": 5},
            "is_active": True,
        },
    )
    assert rule_resp.status_code == 201

    base_time = datetime(2026, 9, 16, 14, 0, 0, tzinfo=UTC)

    # 2. Send 5 transactions within 30 seconds (Frequency rule must not fire)
    for i in range(1, 6):
        txn_time = base_time + timedelta(seconds=i * 5)
        resp = client.post(
            "/api/v1/transactions",
            json={
                "transaction_ref": f"TXN-VEL-{uid}-{i:02d}",
                "account_id": account_id,
                "amount": 25.00 + i,
                "currency": "USD",
                "category": "DIGITAL",
                "occurred_at": txn_time.isoformat(),
            },
        )
        assert resp.status_code == 201
        freq_anomalies = [a for a in resp.json()["anomalies"] if a.get("rule_name") == rule_name]
        assert len(freq_anomalies) == 0

    # 3. Send 6th transaction at second 35 (exceeds max_count of 5 within 1 min -> Frequency rule fires)
    sixth_time = base_time + timedelta(seconds=35)
    resp6 = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": f"TXN-VEL-{uid}-06",
            "account_id": account_id,
            "amount": 99.00,
            "currency": "USD",
            "category": "DIGITAL",
            "occurred_at": sixth_time.isoformat(),
        },
    )
    assert resp6.status_code == 201
    data6 = resp6.json()
    assert data6["anomalies_detected"] >= 1

    freq_anomalies = [a for a in data6["anomalies"] if a.get("rule_name") == rule_name]
    assert len(freq_anomalies) == 1

    freq_anomaly = freq_anomalies[0]
    assert freq_anomaly["severity"] == "CRITICAL"
    assert freq_anomaly["rule_name"] == rule_name
    assert freq_anomaly["details"]["rule_type"] == "FREQUENCY"
    assert freq_anomaly["details"]["window_minutes"] == 1
    assert freq_anomaly["details"]["max_count"] == 5
    assert freq_anomaly["details"]["actual_count"] == 6

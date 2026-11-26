from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from src.core.constants import RuleType


def test_batch_reevaluation_happy_path_and_deduplication(client: TestClient) -> None:
    """Tests retroactive anomaly detection and deduplication (FR-802)."""
    # 1. Ingest historical transactions
    now = datetime.now(UTC)
    tx1_payload = {
        "transaction_ref": f"TXN-REEVAL-1-{uuid.uuid4().hex[:6]}",
        "account_id": "ACC-REEVAL-01",
        "amount": 450.0,
        "currency": "USD",
        "category": "SUPPLIES",
        "merchant_name": "OfficeDepot",
        "occurred_at": (now - timedelta(days=5)).isoformat(),
    }
    tx2_payload = {
        "transaction_ref": f"TXN-REEVAL-2-{uuid.uuid4().hex[:6]}",
        "account_id": "ACC-REEVAL-01",
        "amount": 800.0,
        "currency": "USD",
        "category": "SUPPLIES",
        "merchant_name": "OfficeDepot",
        "occurred_at": (now - timedelta(days=2)).isoformat(),
    }
    r1 = client.post("/api/v1/transactions", json=tx1_payload)
    r2 = client.post("/api/v1/transactions", json=tx2_payload)
    assert r1.status_code == 201
    assert r2.status_code == 201

    # 2. Create a new strict threshold rule (max_amount: 300)
    rule_payload = {
        "name": f"Supplies Ceiling ${uuid.uuid4().hex[:4]}",
        "rule_type": RuleType.THRESHOLD.value,
        "severity": "HIGH",
        "parameters": {"max_amount": 300.0},
        "is_active": True,
    }
    rule_res = client.post("/api/v1/rules", json=rule_payload)
    assert rule_res.status_code == 201
    rule_id = rule_res.json()["id"]

    # 3. Trigger batch re-evaluation for this rule across the last 10 days
    reeval_payload = {
        "date_from": (now - timedelta(days=10)).isoformat(),
        "date_to": (now + timedelta(days=1)).isoformat(),
        "rule_ids": [rule_id],
        "dry_run": False,
    }
    reeval_res = client.post("/api/v1/detection/re-evaluate", json=reeval_payload)
    assert reeval_res.status_code == 200
    data = reeval_res.json()

    assert data["transactions_scanned"] >= 2
    assert data["anomalies_flagged"] >= 2
    assert data["anomalies_persisted"] >= 2
    assert data["duplicates_skipped"] == 0
    assert len(data["new_anomaly_ids"]) >= 2
    assert data["dry_run"] is False

    # 4. Repeat re-evaluation: verify strict deduplication invariant (FR-802 AC)
    repeat_res = client.post("/api/v1/detection/re-evaluate", json=reeval_payload)
    assert repeat_res.status_code == 200
    repeat_data = repeat_res.json()
    assert repeat_data["duplicates_skipped"] >= 2
    assert repeat_data["anomalies_persisted"] == 0
    assert len(repeat_data["new_anomaly_ids"]) == 0


def test_batch_reevaluation_dry_run_simulation(client: TestClient) -> None:
    """Verifies dry_run=True flags anomalies without persisting rows."""
    now = datetime.now(UTC)
    tx_payload = {
        "transaction_ref": f"TXN-DRY-{uuid.uuid4().hex[:6]}",
        "account_id": "ACC-DRY-01",
        "amount": 950.0,
        "currency": "USD",
        "category": "HARDWARE",
        "merchant_name": "Apple",
        "occurred_at": (now - timedelta(days=1)).isoformat(),
    }
    r = client.post("/api/v1/transactions", json=tx_payload)
    assert r.status_code == 201

    rule_payload = {
        "name": f"Hardware Max ${uuid.uuid4().hex[:4]}",
        "rule_type": RuleType.THRESHOLD.value,
        "severity": "CRITICAL",
        "parameters": {"max_amount": 500.0},
        "is_active": True,
    }
    rule_res = client.post("/api/v1/rules", json=rule_payload)
    rule_id = rule_res.json()["id"]

    reeval_payload = {
        "rule_ids": [rule_id],
        "lookback_days": 5,
        "dry_run": True,
    }
    res = client.post("/api/v1/detection/re-evaluate", json=reeval_payload)
    assert res.status_code == 200
    data = res.json()
    assert data["dry_run"] is True
    assert data["anomalies_flagged"] >= 1
    assert data["anomalies_persisted"] == 0
    assert data["new_anomaly_ids"] == []


def test_single_rule_reevaluation_endpoint(client: TestClient) -> None:
    """Verifies POST /api/v1/rules/{id}/reevaluate."""
    now = datetime.now(UTC)
    tx_payload = {
        "transaction_ref": f"TXN-SINGLERULE-{uuid.uuid4().hex[:6]}",
        "account_id": "ACC-SR-01",
        "amount": 1200.0,
        "currency": "USD",
        "category": "TRAVEL",
        "occurred_at": (now - timedelta(days=3)).isoformat(),
    }
    client.post("/api/v1/transactions", json=tx_payload)

    rule_payload = {
        "name": f"Travel Max ${uuid.uuid4().hex[:4]}",
        "rule_type": RuleType.THRESHOLD.value,
        "severity": "HIGH",
        "parameters": {"max_amount": 1000.0},
        "is_active": True,
    }
    rule_res = client.post("/api/v1/rules", json=rule_payload)
    rule_id = rule_res.json()["id"]

    res = client.post(
        f"/api/v1/rules/{rule_id}/reevaluate",
        json={"lookback_days": 10, "dry_run": False},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["anomalies_persisted"] >= 1
    assert rule_id in data["rule_ids_evaluated"]


def test_single_rule_reevaluation_inactive_rejected(client: TestClient) -> None:
    """Verifies 400 Bad Request when re-evaluating an inactive rule."""
    rule_payload = {
        "name": f"Inactive Rule {uuid.uuid4().hex[:4]}",
        "rule_type": RuleType.THRESHOLD.value,
        "severity": "MEDIUM",
        "parameters": {"max_amount": 500.0},
        "is_active": False,
    }
    rule_res = client.post("/api/v1/rules", json=rule_payload)
    rule_id = rule_res.json()["id"]

    res = client.post(
        f"/api/v1/rules/{rule_id}/reevaluate",
        json={"lookback_days": 30},
    )
    assert res.status_code == 400
    body = res.json()
    assert "inactive" in body["detail"].lower()


def test_single_contract_reevaluation_endpoint(client: TestClient) -> None:
    """Verifies POST /api/v1/contracts/{id}/reevaluate."""
    now = datetime.now(UTC)
    vendor_id = f"Vendor-Reeval-{uuid.uuid4().hex[:4]}"

    # Ingest transaction first
    tx_payload = {
        "transaction_ref": f"TXN-CONTRACT-REEVAL-{uuid.uuid4().hex[:6]}",
        "account_id": "ACC-CORP-99",
        "amount": 6000.0,
        "currency": "USD",
        "category": "IT",
        "merchant_name": vendor_id,
        "occurred_at": (now - timedelta(days=2)).isoformat(),
    }
    client.post("/api/v1/transactions", json=tx_payload)

    # Register contract with MAX_AMOUNT = 5000.0
    contract_payload = {
        "name": f"SLA Agreement {uuid.uuid4().hex[:4]}",
        "vendor_id": vendor_id,
        "effective_from": (now - timedelta(days=30)).isoformat(),
        "effective_to": (now + timedelta(days=30)).isoformat(),
        "is_active": True,
        "clauses": [
            {
                "clause_type": "MAX_AMOUNT",
                "parameter_name": "max_transaction_amount",
                "parameter_value": 5000.0,
                "severity": "HIGH",
            }
        ],
    }
    c_res = client.post("/api/v1/contracts", json=contract_payload)
    assert c_res.status_code == 201
    contract_id = c_res.json()["id"]

    reeval_res = client.post(
        f"/api/v1/contracts/{contract_id}/reevaluate",
        json={"lookback_days": 10, "dry_run": False},
    )
    assert reeval_res.status_code == 200
    data = reeval_res.json()
    assert data["anomalies_flagged"] >= 1
    assert data["anomalies_persisted"] >= 1


def test_reevaluation_404_for_nonexistent_ids(client: TestClient) -> None:
    """Verifies 404 Problem Details when non-existent UUIDs are passed."""
    random_id = str(uuid.uuid4())
    r_res = client.post(f"/api/v1/rules/{random_id}/reevaluate", json={"lookback_days": 30})
    assert r_res.status_code == 404
    assert r_res.headers["content-type"].startswith("application/problem+json")

    c_res = client.post(f"/api/v1/contracts/{random_id}/reevaluate", json={"lookback_days": 30})
    assert c_res.status_code == 404
    assert c_res.headers["content-type"].startswith("application/problem+json")

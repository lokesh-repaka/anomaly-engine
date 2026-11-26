from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.constants import AnomalyStatus, RuleType, Severity
from src.models.anomaly import Anomaly
from src.models.rule import Rule
from src.models.transaction import Transaction


def test_create_rule_success(client: TestClient) -> None:
    """Verifies creating a valid threshold detection rule via POST /api/v1/rules."""
    payload = {
        "name": "High Value API Spend",
        "description": "Flags software transactions above $10,000",
        "rule_type": "THRESHOLD",
        "severity": "HIGH",
        "parameters": {"max_amount": 10000.0, "category": "SOFTWARE"},
        "is_active": True,
    }
    response = client.post("/api/v1/rules", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == payload["name"]
    assert data["rule_type"] == "THRESHOLD"
    assert data["severity"] == "HIGH"
    assert data["is_active"] is True
    assert "id" in data
    assert "created_at" in data


def test_create_rule_duplicate_name_conflict(client: TestClient) -> None:
    """Verifies that creating a rule with an already existing name returns 409 Conflict."""
    payload = {
        "name": "Duplicate Name Rule",
        "rule_type": "THRESHOLD",
        "severity": "MEDIUM",
        "parameters": {"max_amount": 500.0},
    }
    resp1 = client.post("/api/v1/rules", json=payload)
    assert resp1.status_code == 201

    resp2 = client.post("/api/v1/rules", json=payload)
    assert resp2.status_code == 409
    assert resp2.headers.get("content-type") == "application/problem+json"
    err = resp2.json()
    assert err["status"] == 409
    assert "already exists" in err["detail"]
    assert err["code"] == "RULE_NAME_CONFLICT"


def test_create_rule_invalid_threshold_parameters(client: TestClient) -> None:
    """Verifies parameter validation for THRESHOLD rules."""
    # Missing max_amount
    resp = client.post(
        "/api/v1/rules",
        json={
            "name": "Missing Max",
            "rule_type": "THRESHOLD",
            "severity": "LOW",
            "parameters": {},
        },
    )
    assert resp.status_code == 400
    assert "max_amount" in resp.json()["detail"]

    # Negative max_amount
    resp2 = client.post(
        "/api/v1/rules",
        json={
            "name": "Negative Max",
            "rule_type": "THRESHOLD",
            "severity": "LOW",
            "parameters": {"max_amount": -100},
        },
    )
    assert resp2.status_code == 400
    assert "positive number" in resp2.json()["detail"]


def test_create_rule_invalid_duplicate_and_frequency_parameters(client: TestClient) -> None:
    """Verifies parameter validation for DUPLICATE and FREQUENCY rules."""
    # Invalid window_minutes in duplicate
    resp1 = client.post(
        "/api/v1/rules",
        json={
            "name": "Bad Duplicate Win",
            "rule_type": "DUPLICATE",
            "severity": "HIGH",
            "parameters": {"window_minutes": -5},
        },
    )
    assert resp1.status_code == 400
    assert "positive integer" in resp1.json()["detail"]

    # Invalid max_count in frequency
    resp2 = client.post(
        "/api/v1/rules",
        json={
            "name": "Bad Frequency Count",
            "rule_type": "FREQUENCY",
            "severity": "HIGH",
            "parameters": {"window_minutes": 10, "max_count": 0},
        },
    )
    assert resp2.status_code == 400
    assert "positive integer" in resp2.json()["detail"]


def test_list_rules(client: TestClient) -> None:
    """Verifies GET /api/v1/rules returns all configured rules."""
    # Create 2 rules
    client.post(
        "/api/v1/rules",
        json={
            "name": "Rule Alpha",
            "rule_type": "THRESHOLD",
            "severity": "LOW",
            "parameters": {"max_amount": 1000},
        },
    )
    client.post(
        "/api/v1/rules",
        json={
            "name": "Rule Beta",
            "rule_type": "DUPLICATE",
            "severity": "HIGH",
            "parameters": {"window_minutes": 5},
        },
    )

    response = client.get("/api/v1/rules")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    names = [r["name"] for r in data]
    assert "Rule Alpha" in names
    assert "Rule Beta" in names


def test_get_rule_by_id(client: TestClient) -> None:
    """Verifies GET /api/v1/rules/{id} for both found and 404 cases."""
    create_resp = client.post(
        "/api/v1/rules",
        json={
            "name": "Lookup Rule",
            "rule_type": "THRESHOLD",
            "severity": "MEDIUM",
            "parameters": {"max_amount": 2500},
        },
    )
    rule_id = create_resp.json()["id"]

    response = client.get(f"/api/v1/rules/{rule_id}")
    assert response.status_code == 200
    assert response.json()["id"] == rule_id

    # Nonexistent UUID
    fake_id = str(uuid.uuid4())
    not_found_resp = client.get(f"/api/v1/rules/{fake_id}")
    assert not_found_resp.status_code == 404
    assert not_found_resp.headers.get("content-type") == "application/problem+json"


def test_update_rule_status(client: TestClient) -> None:
    """Verifies PATCH /api/v1/rules/{id}/status toggles active state."""
    create_resp = client.post(
        "/api/v1/rules",
        json={
            "name": "Status Rule",
            "rule_type": "THRESHOLD",
            "severity": "HIGH",
            "parameters": {"max_amount": 5000},
            "is_active": True,
        },
    )
    rule_id = create_resp.json()["id"]

    # Deactivate
    resp_patch = client.patch(f"/api/v1/rules/{rule_id}/status", json={"is_active": False})
    assert resp_patch.status_code == 200
    assert resp_patch.json()["is_active"] is False

    # Reactivate
    resp_reactivate = client.patch(f"/api/v1/rules/{rule_id}/status", json={"is_active": True})
    assert resp_reactivate.status_code == 200
    assert resp_reactivate.json()["is_active"] is True


def test_delete_rule(client: TestClient) -> None:
    """Verifies DELETE /api/v1/rules/{id} deletes rule and returns 204."""
    create_resp = client.post(
        "/api/v1/rules",
        json={
            "name": "Deletable Rule",
            "rule_type": "THRESHOLD",
            "severity": "LOW",
            "parameters": {"max_amount": 100},
        },
    )
    rule_id = create_resp.json()["id"]

    del_resp = client.delete(f"/api/v1/rules/{rule_id}")
    assert del_resp.status_code == 204

    # Subsequent GET returns 404
    get_resp = client.get(f"/api/v1/rules/{rule_id}")
    assert get_resp.status_code == 404


def test_get_rule_stats(client: TestClient, db_session: Session) -> None:
    """Verifies GET /api/v1/rules/{id}/stats computes precision and triage counts correctly."""
    # Create rule
    rule = Rule(
        name="Stats Target Rule",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 500.0},
    )
    db_session.add(rule)
    db_session.commit()
    db_session.refresh(rule)

    # Create transaction
    txn = Transaction(
        transaction_ref="TXN-STATS-01",
        account_id="ACC-ST",
        amount=Decimal("1000.00"),
        category="MISC",
        occurred_at=datetime.now(UTC),
    )
    db_session.add(txn)
    db_session.commit()
    db_session.refresh(txn)

    # Insert 4 anomalies for this rule: 2 CONFIRMED, 1 DISMISSED, 1 OPEN
    a1 = Anomaly(
        transaction_id=txn.id,
        rule_id=rule.id,
        account_id="ACC-ST",
        severity="HIGH",
        status=AnomalyStatus.CONFIRMED.value,
    )
    a2 = Anomaly(
        transaction_id=txn.id,
        rule_id=rule.id,
        account_id="ACC-ST",
        severity="HIGH",
        status=AnomalyStatus.CONFIRMED.value,
    )
    a3 = Anomaly(
        transaction_id=txn.id,
        rule_id=rule.id,
        account_id="ACC-ST",
        severity="HIGH",
        status=AnomalyStatus.DISMISSED.value,
    )
    a4 = Anomaly(
        transaction_id=txn.id,
        rule_id=rule.id,
        account_id="ACC-ST",
        severity="HIGH",
        status=AnomalyStatus.OPEN.value,
    )
    db_session.add_all([a1, a2, a3, a4])
    db_session.commit()

    stats_resp = client.get(f"/api/v1/rules/{rule.id}/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert stats["rule_id"] == str(rule.id)
    assert stats["total_triggered"] == 4
    assert stats["confirmed_count"] == 2
    assert stats["dismissed_count"] == 1
    assert stats["open_count"] == 1
    # precision_rate = 2 / (2 + 1) = 2/3 = 0.6667
    assert stats["precision_rate"] == 0.6667

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.constants import AnomalyStatus, FeedbackDecision, RuleType, Severity
from src.models.anomaly import Anomaly
from src.models.rule import Rule
from src.models.transaction import Transaction


def test_list_anomalies_empty(client: TestClient) -> None:
    """Verifies GET /api/v1/anomalies returns empty collection when no anomalies exist."""
    response = client.get("/api/v1/anomalies")
    assert response.status_code == 200
    data = response.json()
    assert data["items"] == []
    assert data["pagination"]["total"] == 0
    assert data["pagination"]["has_next"] is False


def test_list_anomalies_filters_and_pagination(client: TestClient, db_session: Session) -> None:
    """Verifies filtering by status, severity, account_id, and pagination."""
    # Seed transaction
    txn = Transaction(
        transaction_ref="TXN-ANOM-LIST-01",
        account_id="ACC-FILTER-1",
        amount=Decimal("12000.00"),
        category="TECH",
        occurred_at=datetime.now(UTC),
    )
    db_session.add(txn)
    db_session.commit()
    db_session.refresh(txn)

    # Seed 3 anomalies
    a1 = Anomaly(
        transaction_id=txn.id,
        account_id="ACC-FILTER-1",
        severity=Severity.HIGH.value,
        status=AnomalyStatus.OPEN.value,
    )
    a2 = Anomaly(
        transaction_id=txn.id,
        account_id="ACC-FILTER-1",
        severity=Severity.MEDIUM.value,
        status=AnomalyStatus.CONFIRMED.value,
    )
    a3 = Anomaly(
        transaction_id=txn.id,
        account_id="ACC-FILTER-2",
        severity=Severity.HIGH.value,
        status=AnomalyStatus.OPEN.value,
    )
    db_session.add_all([a1, a2, a3])
    db_session.commit()

    # Filter by status=OPEN
    resp_open = client.get("/api/v1/anomalies?status=OPEN")
    assert resp_open.status_code == 200
    data_open = resp_open.json()
    assert data_open["pagination"]["total"] == 2
    assert all(item["status"] == "OPEN" for item in data_open["items"])

    # Filter by severity=HIGH and account_id=ACC-FILTER-1
    resp_filtered = client.get("/api/v1/anomalies?severity=HIGH&account_id=ACC-FILTER-1")
    assert resp_filtered.status_code == 200
    data_filtered = resp_filtered.json()
    assert data_filtered["pagination"]["total"] == 1
    assert data_filtered["items"][0]["account_id"] == "ACC-FILTER-1"
    assert data_filtered["items"][0]["severity"] == "HIGH"

    # Test pagination
    resp_page = client.get("/api/v1/anomalies?page=1&page_size=2")
    assert resp_page.status_code == 200
    data_page = resp_page.json()
    assert len(data_page["items"]) == 2
    assert data_page["pagination"]["total"] == 3
    assert data_page["pagination"]["has_next"] is True


def test_get_anomaly_by_id(client: TestClient, db_session: Session) -> None:
    """Verifies GET /api/v1/anomalies/{id} returns relational context."""
    rule = Rule(
        name="Anomaly Context Rule",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 5000.0},
    )
    db_session.add(rule)
    db_session.commit()
    db_session.refresh(rule)

    txn = Transaction(
        transaction_ref="TXN-CTX-01",
        account_id="ACC-CTX",
        amount=Decimal("9999.00"),
        category="TRAVEL",
        occurred_at=datetime.now(UTC),
    )
    db_session.add(txn)
    db_session.commit()
    db_session.refresh(txn)

    anomaly = Anomaly(
        transaction_id=txn.id,
        rule_id=rule.id,
        account_id=txn.account_id,
        severity=Severity.HIGH.value,
        status=AnomalyStatus.OPEN.value,
        details={"threshold": 5000.0, "actual_amount": 9999.0},
    )
    db_session.add(anomaly)
    db_session.commit()
    db_session.refresh(anomaly)

    resp = client.get(f"/api/v1/anomalies/{anomaly.id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == str(anomaly.id)
    assert data["account_id"] == "ACC-CTX"
    assert data["severity"] == "HIGH"
    assert data["status"] == "OPEN"
    assert data["transaction"]["transaction_ref"] == "TXN-CTX-01"
    assert data["rule"]["name"] == "Anomaly Context Rule"

    # Nonexistent ID returns 404
    fake_id = str(uuid.uuid4())
    resp_404 = client.get(f"/api/v1/anomalies/{fake_id}")
    assert resp_404.status_code == 404
    assert resp_404.headers.get("content-type") == "application/problem+json"


def test_triage_anomaly_lifecycle(client: TestClient, db_session: Session) -> None:
    """Verifies full triage lifecycle: OPEN -> CONFIRMED, and preventing re-triage."""
    txn = Transaction(
        transaction_ref="TXN-TRIAGE-01",
        account_id="ACC-TR",
        amount=Decimal("1500.00"),
        category="SUPPLIES",
        occurred_at=datetime.now(UTC),
    )
    db_session.add(txn)
    db_session.commit()
    db_session.refresh(txn)

    anomaly = Anomaly(
        transaction_id=txn.id,
        account_id=txn.account_id,
        severity=Severity.MEDIUM.value,
        status=AnomalyStatus.OPEN.value,
    )
    db_session.add(anomaly)
    db_session.commit()
    db_session.refresh(anomaly)

    # 1. Triage as CONFIRMED
    triage_payload = {
        "decision": FeedbackDecision.CONFIRMED.value,
        "reviewer": "analyst_alice",
        "notes": "Verified fraud with account holder.",
    }
    resp = client.patch(f"/api/v1/anomalies/{anomaly.id}/triage", json=triage_payload)
    assert resp.status_code == 200
    triage_data = resp.json()
    assert triage_data["id"] == str(anomaly.id)
    assert triage_data["status"] == "CONFIRMED"
    assert triage_data["feedback"]["decision"] == "CONFIRMED"
    assert triage_data["feedback"]["reviewer"] == "analyst_alice"
    assert triage_data["feedback"]["notes"] == "Verified fraud with account holder."

    # 2. Attempting to re-triage returns 409 Conflict
    repeat_payload = {
        "decision": FeedbackDecision.DISMISSED.value,
        "reviewer": "analyst_bob",
        "notes": "Attempting to change decision",
    }
    resp_conflict = client.patch(f"/api/v1/anomalies/{anomaly.id}/triage", json=repeat_payload)
    assert resp_conflict.status_code == 409
    assert resp_conflict.headers.get("content-type") == "application/problem+json"
    err = resp_conflict.json()
    assert err["code"] == "ANOMALY_ALREADY_TRIAGED"
    assert "already been triaged" in err["detail"]


def test_triage_invalid_inputs(client: TestClient, db_session: Session) -> None:
    """Verifies validation errors and 404s for triage endpoint."""
    # Nonexistent anomaly ID -> 404
    fake_id = str(uuid.uuid4())
    resp_404 = client.patch(
        f"/api/v1/anomalies/{fake_id}/triage",
        json={"decision": "CONFIRMED", "reviewer": "user1"},
    )
    assert resp_404.status_code == 404

    # Invalid decision enum -> 422
    txn = Transaction(
        transaction_ref="TXN-TRIAGE-02",
        account_id="ACC-TR",
        amount=Decimal("500.00"),
        category="OFFICE",
        occurred_at=datetime.now(UTC),
    )
    db_session.add(txn)
    db_session.commit()
    db_session.refresh(txn)

    anom = Anomaly(
        transaction_id=txn.id,
        account_id="ACC-TR",
        severity="LOW",
        status=AnomalyStatus.OPEN.value,
    )
    db_session.add(anom)
    db_session.commit()
    db_session.refresh(anom)

    resp_422 = client.patch(
        f"/api/v1/anomalies/{anom.id}/triage",
        json={"decision": "MAYBE", "reviewer": "user1"},
    )
    assert resp_422.status_code == 422
    assert resp_422.headers.get("content-type") == "application/problem+json"

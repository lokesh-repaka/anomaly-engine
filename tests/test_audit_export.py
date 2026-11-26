from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.constants import (
    DetectionMethod,
    FeedbackDecision,
    Severity,
)
from src.models.anomaly import Anomaly
from src.models.feedback import AnomalyFeedback
from src.models.rule import Rule
from src.models.transaction import Transaction


def test_export_anomalies_csv_streaming(client: TestClient, db_session: Session) -> None:
    """Verifies that GET /api/v1/anomalies/export streams valid CSV filtered by tenant."""
    tenant = f"export-test-{uuid.uuid4().hex[:6]}"
    now = datetime.now(UTC)

    # Seed transactions and anomalies for tenant
    tx1 = Transaction(
        id=uuid.uuid4(),
        transaction_ref=f"TX-{uuid.uuid4().hex[:8]}",
        account_id="ACC-EXP-001",
        amount=1500.00,
        currency="USD",
        category="WIRE",
        occurred_at=now,
        tenant_id=tenant,
    )
    tx2 = Transaction(
        id=uuid.uuid4(),
        transaction_ref=f"TX-{uuid.uuid4().hex[:8]}",
        account_id="ACC-EXP-002",
        amount=25000.00,
        currency="USD",
        category="TRANSFER",
        occurred_at=now,
        tenant_id=tenant,
    )
    db_session.add_all([tx1, tx2])
    db_session.flush()

    rule = Rule(
        id=uuid.uuid4(),
        name=f"Rule-Export-{uuid.uuid4().hex[:4]}",
        rule_type="THRESHOLD",
        parameters={"field": "amount", "operator": ">", "threshold": 1000},
        severity="HIGH",
        is_active=True,
        tenant_id=tenant,
    )
    db_session.add(rule)
    db_session.flush()

    anom1 = Anomaly(
        id=uuid.uuid4(),
        transaction_id=tx1.id,
        rule_id=rule.id,
        account_id=tx1.account_id,
        severity=Severity.HIGH.value,
        detection_method=DetectionMethod.RULE.value,
        status="OPEN",
        tenant_id=tenant,
    )
    anom2 = Anomaly(
        id=uuid.uuid4(),
        transaction_id=tx2.id,
        rule_id=rule.id,
        account_id=tx2.account_id,
        severity=Severity.CRITICAL.value,
        detection_method=DetectionMethod.STATISTICAL.value,
        status="CONFIRMED",
        tenant_id=tenant,
    )
    db_session.add_all([anom1, anom2])
    db_session.flush()

    # Add feedback to anom2
    feedback = AnomalyFeedback(
        id=uuid.uuid4(),
        anomaly_id=anom2.id,
        decision=FeedbackDecision.CONFIRMED.value,
        notes="Confirmed fraudulent wire transfer",
        reviewer="officer@test.com",
    )
    db_session.add(feedback)
    db_session.commit()

    resp = client.get(
        "/api/v1/anomalies/export?format=csv",
        headers={"X-Tenant-ID": tenant},
    )
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    assert "attachment; filename=" in resp.headers["content-disposition"]

    reader = csv.DictReader(io.StringIO(resp.text))
    rows = list(reader)
    assert len(rows) == 2

    # Check headers and row details
    expected_fields = {
        "anomaly_id",
        "transaction_ref",
        "severity",
        "human_decision",
        "triage_notes",
    }
    assert expected_fields.issubset(set(reader.fieldnames or []))

    critical_row = next(r for r in rows if r["severity"] == "CRITICAL")
    assert critical_row["human_decision"] == "CONFIRMED"
    assert "fraudulent wire transfer" in critical_row["triage_notes"]


def test_export_transactions_csv_streaming(client: TestClient, db_session: Session) -> None:
    """Verifies that GET /api/v1/transactions/export streams valid CSV scoped to tenant."""
    tenant = f"tx-export-{uuid.uuid4().hex[:6]}"
    now = datetime.now(UTC)

    txs = [
        Transaction(
            id=uuid.uuid4(),
            transaction_ref=f"TX-STREAM-{i}",
            account_id="ACC-STREAM-01",
            amount=100.0 * i,
            currency="USD",
            category="ONLINE",
            occurred_at=now,
            tenant_id=tenant,
        )
        for i in range(1, 4)
    ]
    db_session.add_all(txs)
    db_session.commit()

    resp = client.get(
        "/api/v1/transactions/export?format=csv",
        headers={"X-Tenant-ID": tenant},
    )
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]

    reader = csv.DictReader(io.StringIO(resp.text))
    rows = list(reader)
    assert len(rows) == 3
    refs = {r["transaction_ref"] for r in rows}
    assert refs == {"TX-STREAM-1", "TX-STREAM-2", "TX-STREAM-3"}


def test_export_precision_report_json_and_csv(client: TestClient, db_session: Session) -> None:
    """Verifies that GET /api/v1/reports/precision aggregates triage statistics accurately."""
    tenant = f"rep-test-{uuid.uuid4().hex[:6]}"
    now = datetime.now(UTC)

    rule = Rule(
        id=uuid.uuid4(),
        name=f"PrecisionRule-{uuid.uuid4().hex[:4]}",
        rule_type="THRESHOLD",
        parameters={"field": "amount", "operator": ">", "threshold": 500},
        severity="HIGH",
        is_active=True,
        tenant_id=tenant,
    )
    db_session.add(rule)
    db_session.flush()

    # Seed 3 anomalies: 2 confirmed, 1 dismissed
    for i, dec in enumerate(["CONFIRMED", "CONFIRMED", "DISMISSED"]):
        tx = Transaction(
            id=uuid.uuid4(),
            transaction_ref=f"TX-PREC-{i}",
            account_id="ACC-PREC",
            amount=1000.0,
            currency="USD",
            category="WIRE",
            occurred_at=now,
            tenant_id=tenant,
        )
        db_session.add(tx)
        db_session.flush()

        anom = Anomaly(
            id=uuid.uuid4(),
            transaction_id=tx.id,
            rule_id=rule.id,
            account_id=tx.account_id,
            severity=Severity.HIGH.value,
            detection_method=DetectionMethod.RULE.value,
            status=dec,
            tenant_id=tenant,
        )
        db_session.add(anom)
        db_session.flush()

        feedback = AnomalyFeedback(
            id=uuid.uuid4(),
            anomaly_id=anom.id,
            decision=dec,
            reviewer="compliance@test.com",
        )
        db_session.add(feedback)

    db_session.commit()

    # 1. Test JSON format
    resp_json = client.get("/api/v1/reports/precision?format=json", headers={"X-Tenant-ID": tenant})
    assert resp_json.status_code == 200
    data = resp_json.json()
    assert data["summary"]["total_confirmed"] == 2
    assert data["summary"]["total_dismissed"] == 1
    assert data["summary"]["overall_precision"] == pytest.approx(0.6667, rel=1e-3)
    assert len(data["rules"]) == 1
    assert data["rules"][0]["confirmed_count"] == 2

    # 2. Test CSV format
    resp_csv = client.get("/api/v1/reports/precision?format=csv", headers={"X-Tenant-ID": tenant})
    assert resp_csv.status_code == 200
    assert "text/csv" in resp_csv.headers["content-type"]
    reader = csv.DictReader(io.StringIO(resp_csv.text))
    csv_rows = list(reader)
    assert len(csv_rows) == 1
    assert csv_rows[0]["confirmed_count"] == "2"
    assert csv_rows[0]["dismissed_count"] == "1"


def test_export_strict_isolation_between_tenants(client: TestClient, db_session: Session) -> None:
    """Verifies that Tenant A cannot export Tenant B's transactions or anomalies."""
    tenant_a = f"iso-a-{uuid.uuid4().hex[:6]}"
    tenant_b = f"iso-b-{uuid.uuid4().hex[:6]}"
    now = datetime.now(UTC)

    tx_a = Transaction(
        id=uuid.uuid4(),
        transaction_ref=f"TX-A-{uuid.uuid4().hex[:4]}",
        account_id="ACC-A",
        amount=50.0,
        currency="USD",
        category="PAYMENT",
        occurred_at=now,
        tenant_id=tenant_a,
    )
    tx_b = Transaction(
        id=uuid.uuid4(),
        transaction_ref=f"TX-B-{uuid.uuid4().hex[:4]}",
        account_id="ACC-B",
        amount=999.0,
        currency="USD",
        category="PAYMENT",
        occurred_at=now,
        tenant_id=tenant_b,
    )
    db_session.add_all([tx_a, tx_b])
    db_session.commit()

    resp_a = client.get("/api/v1/transactions/export", headers={"X-Tenant-ID": tenant_a})
    rows_a = list(csv.DictReader(io.StringIO(resp_a.text)))
    assert len(rows_a) == 1
    assert rows_a[0]["account_id"] == "ACC-A"

    resp_b = client.get("/api/v1/transactions/export", headers={"X-Tenant-ID": tenant_b})
    rows_b = list(csv.DictReader(io.StringIO(resp_b.text)))
    assert len(rows_b) == 1
    assert rows_b[0]["account_id"] == "ACC-B"


def test_export_query_filters(client: TestClient, db_session: Session) -> None:
    """Verifies that query filters (severity, status, dates, amounts) function properly."""
    tenant = f"filt-{uuid.uuid4().hex[:6]}"
    now = datetime.now(UTC)

    rule = Rule(
        id=uuid.uuid4(),
        name=f"Rule-{uuid.uuid4().hex[:4]}",
        rule_type="THRESHOLD",
        severity=Severity.HIGH.value,
        parameters={"max_amount": 500.0},
        tenant_id=tenant,
    )
    db_session.add(rule)
    db_session.flush()

    tx = Transaction(
        id=uuid.uuid4(),
        transaction_ref=f"TX-FILT-{uuid.uuid4().hex[:4]}",
        account_id="ACC-FILT",
        amount=600.0,
        currency="USD",
        category="TECH",
        occurred_at=now,
        tenant_id=tenant,
    )
    db_session.add(tx)
    db_session.flush()

    anom = Anomaly(
        id=uuid.uuid4(),
        transaction_id=tx.id,
        rule_id=rule.id,
        account_id=tx.account_id,
        severity=Severity.HIGH.value,
        detection_method=DetectionMethod.RULE.value,
        status="OPEN",
        tenant_id=tenant,
    )
    db_session.add(anom)
    db_session.commit()

    # Query with all anomaly filters
    anom_params = {
        "status": "OPEN",
        "severity": "HIGH",
        "rule_id": str(rule.id),
        "account_id": "ACC-FILT",
        "start_date": (now - timedelta(days=1)).isoformat(),
        "end_date": (now + timedelta(days=1)).isoformat(),
    }
    resp_anom = client.get(
        "/api/v1/anomalies/export",
        params=anom_params,
        headers={"X-Tenant-ID": tenant},
    )
    assert resp_anom.status_code == 200
    rows = list(csv.DictReader(io.StringIO(resp_anom.text)))
    assert len(rows) == 1

    # Query with all transaction filters
    tx_params = {
        "category": "TECH",
        "min_amount": 100.0,
        "max_amount": 1000.0,
        "start_date": (now - timedelta(days=1)).isoformat(),
        "end_date": (now + timedelta(days=1)).isoformat(),
    }
    resp_tx = client.get(
        "/api/v1/transactions/export",
        params=tx_params,
        headers={"X-Tenant-ID": tenant},
    )
    assert resp_tx.status_code == 200
    tx_rows = list(csv.DictReader(io.StringIO(resp_tx.text)))
    assert len(tx_rows) == 1

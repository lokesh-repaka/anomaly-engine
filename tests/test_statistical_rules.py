from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from src.core.constants import DetectionMethod, RuleType, Severity
from src.models.rule import Rule
from src.models.transaction import Transaction
from src.rules.statistical import ZScoreRule


def test_zscore_rule_flags_high_outlier(db_session: Session) -> None:
    """Verifies that an incoming transaction higher than historical mean is flagged."""
    account = f"ACC-{uuid.uuid4().hex[:8]}"
    base_time = datetime(2026, 9, 15, 12, 0, 0, tzinfo=UTC)

    # Seed 10 baseline transactions around $100 (mean ≈ 100, std ≈ 3.16)
    amounts = [95.0, 100.0, 105.0, 98.0, 102.0, 100.0, 99.0, 101.0, 100.0, 100.0]
    for i, amt in enumerate(amounts):
        tx = Transaction(
            transaction_ref=f"TX-SEED-{i}-{uuid.uuid4().hex[:6]}",
            account_id=account,
            amount=Decimal(str(amt)),
            currency="USD",
            category="GENERAL",
            occurred_at=base_time - timedelta(days=10 - i),
        )
        db_session.add(tx)
    db_session.commit()

    rule_entity = Rule(
        name="Test Z-Score Outlier Rule",
        rule_type=RuleType.STATISTICAL.value,
        severity=Severity.HIGH.value,
        parameters={"threshold": 3.0, "min_samples": 5, "window_days": 30},
        is_active=True,
    )
    rule = ZScoreRule(rule_entity)

    # Normal transaction ($102) -> should NOT trigger
    normal_tx = Transaction(
        transaction_ref=f"TX-NORM-{uuid.uuid4().hex[:6]}",
        account_id=account,
        amount=Decimal("102.00"),
        currency="USD",
        category="GENERAL",
        occurred_at=base_time,
    )
    assert rule.evaluate(normal_tx, db_session) is None

    # Massive outlier transaction ($1,000.00) -> should trigger HIGH severity anomaly
    outlier_tx = Transaction(
        transaction_ref=f"TX-OUTLIER-{uuid.uuid4().hex[:6]}",
        account_id=account,
        amount=Decimal("1000.00"),
        currency="USD",
        category="GENERAL",
        occurred_at=base_time,
    )
    res = rule.evaluate(outlier_tx, db_session)
    assert res is not None
    assert res.rule_type == RuleType.STATISTICAL.value
    assert res.severity == Severity.HIGH.value
    assert res.detection_method == DetectionMethod.STATISTICAL.value
    assert res.details["sample_count"] == 10
    assert res.details["rolling_mean"] == pytest.approx(100.0, abs=0.1)
    assert res.details["z_score"] > 3.0
    assert res.details["actual_amount"] == 1000.0


def test_zscore_rule_insufficient_samples_guard(db_session: Session) -> None:
    """Verifies that an account with fewer than min_samples is not flagged."""
    account = f"ACC-{uuid.uuid4().hex[:8]}"
    base_time = datetime(2026, 9, 15, 12, 0, 0, tzinfo=UTC)

    # Seed only 3 transactions when min_samples is 5
    for i in range(3):
        tx = Transaction(
            transaction_ref=f"TX-SEED-{i}-{uuid.uuid4().hex[:6]}",
            account_id=account,
            amount=Decimal("100.00"),
            currency="USD",
            category="GENERAL",
            occurred_at=base_time - timedelta(days=5 - i),
        )
        db_session.add(tx)
    db_session.commit()

    rule_entity = Rule(
        name="Test Z-Score Guard Rule",
        rule_type=RuleType.STATISTICAL.value,
        severity=Severity.HIGH.value,
        parameters={"threshold": 3.0, "min_samples": 5, "window_days": 30},
        is_active=True,
    )
    rule = ZScoreRule(rule_entity)

    # Even a massive amount should not trigger without enough baseline history
    high_tx = Transaction(
        transaction_ref=f"TX-HIGH-{uuid.uuid4().hex[:6]}",
        account_id=account,
        amount=Decimal("5000.00"),
        currency="USD",
        category="GENERAL",
        occurred_at=base_time,
    )
    assert rule.evaluate(high_tx, db_session) is None


def test_zscore_rule_category_specific_isolation(db_session: Session) -> None:
    """Verifies category_specific=True isolates the distribution to matching category."""
    account = f"ACC-{uuid.uuid4().hex[:8]}"
    base_time = datetime(2026, 9, 15, 12, 0, 0, tzinfo=UTC)

    # 5 transactions in TRAVEL at $1,000 each
    for i in range(5):
        db_session.add(
            Transaction(
                transaction_ref=f"TX-TRAVEL-{i}-{uuid.uuid4().hex[:6]}",
                account_id=account,
                amount=Decimal("1000.00"),
                currency="USD",
                category="TRAVEL",
                occurred_at=base_time - timedelta(days=10 - i),
            )
        )
    # 5 transactions in GROCERY at $50 each
    for i in range(5):
        db_session.add(
            Transaction(
                transaction_ref=f"TX-GROCERY-{i}-{uuid.uuid4().hex[:6]}",
                account_id=account,
                amount=Decimal("50.00"),
                currency="USD",
                category="GROCERY",
                occurred_at=base_time - timedelta(days=10 - i),
            )
        )
    db_session.commit()

    rule_entity = Rule(
        name="Category Z-Score Rule",
        rule_type=RuleType.STATISTICAL.value,
        severity=Severity.HIGH.value,
        parameters={"threshold": 2.0, "min_samples": 5, "category_specific": True},
        is_active=True,
    )
    rule = ZScoreRule(rule_entity)

    # $1,000 for TRAVEL -> matches TRAVEL baseline ($1,000 mean) -> NOT an anomaly
    travel_tx = Transaction(
        transaction_ref=f"TX-TEST-TRAVEL-{uuid.uuid4().hex[:6]}",
        account_id=account,
        amount=Decimal("1000.00"),
        currency="USD",
        category="TRAVEL",
        occurred_at=base_time,
    )
    assert rule.evaluate(travel_tx, db_session) is None

    # $1,000 for GROCERY -> deviates wildly from GROCERY baseline ($50 mean) -> ANOMALY!
    grocery_tx = Transaction(
        transaction_ref=f"TX-TEST-GROCERY-{uuid.uuid4().hex[:6]}",
        account_id=account,
        amount=Decimal("1000.00"),
        currency="USD",
        category="GROCERY",
        occurred_at=base_time,
    )
    res = rule.evaluate(grocery_tx, db_session)
    assert res is not None
    assert res.details["rolling_mean"] == 50.0
    assert res.details["category"] == "GROCERY"


def test_zscore_rule_zero_variance_handling(db_session: Session) -> None:
    """Verifies that accounts with uniform transaction history handle zero variance gracefully."""
    account = f"ACC-{uuid.uuid4().hex[:8]}"
    base_time = datetime(2026, 9, 15, 12, 0, 0, tzinfo=UTC)

    # 6 identical transactions of $75.00
    for i in range(6):
        db_session.add(
            Transaction(
                transaction_ref=f"TX-SEED-{i}-{uuid.uuid4().hex[:6]}",
                account_id=account,
                amount=Decimal("75.00"),
                currency="USD",
                category="SUBSCRIPTION",
                occurred_at=base_time - timedelta(days=6 - i),
            )
        )
    db_session.commit()

    rule_entity = Rule(
        name="Zero Variance Test Rule",
        rule_type=RuleType.STATISTICAL.value,
        severity=Severity.HIGH.value,
        parameters={"threshold": 3.0, "min_samples": 5},
        is_active=True,
    )
    rule = ZScoreRule(rule_entity)

    # Another $75.00 transaction matches zero variance baseline -> clean pass
    same_tx = Transaction(
        transaction_ref=f"TX-SAME-{uuid.uuid4().hex[:6]}",
        account_id=account,
        amount=Decimal("75.00"),
        currency="USD",
        category="SUBSCRIPTION",
        occurred_at=base_time,
    )
    assert rule.evaluate(same_tx, db_session) is None

    # A $150.00 transaction deviates from zero variance -> flagged as outlier
    diff_tx = Transaction(
        transaction_ref=f"TX-DIFF-{uuid.uuid4().hex[:6]}",
        account_id=account,
        amount=Decimal("150.00"),
        currency="USD",
        category="SUBSCRIPTION",
        occurred_at=base_time,
    )
    res = rule.evaluate(diff_tx, db_session)
    assert res is not None
    assert res.details["rolling_std"] == 0.0
    assert res.details["z_score"] >= 999.0


def test_zscore_rule_window_days_filter(db_session: Session) -> None:
    """Verifies that transactions older than window_days are excluded from sample distribution."""
    account = f"ACC-{uuid.uuid4().hex[:8]}"
    base_time = datetime(2026, 9, 15, 12, 0, 0, tzinfo=UTC)

    # 5 transactions from 60 days ago
    for i in range(5):
        db_session.add(
            Transaction(
                transaction_ref=f"TX-OLD-{i}-{uuid.uuid4().hex[:6]}",
                account_id=account,
                amount=Decimal("100.00"),
                currency="USD",
                category="GENERAL",
                occurred_at=base_time - timedelta(days=60 - i),
            )
        )
    # Only 2 transactions within last 30 days
    for i in range(2):
        db_session.add(
            Transaction(
                transaction_ref=f"TX-RECENT-{i}-{uuid.uuid4().hex[:6]}",
                account_id=account,
                amount=Decimal("100.00"),
                currency="USD",
                category="GENERAL",
                occurred_at=base_time - timedelta(days=5 - i),
            )
        )
    db_session.commit()

    rule_entity = Rule(
        name="Window Days Test Rule",
        rule_type=RuleType.STATISTICAL.value,
        severity=Severity.HIGH.value,
        parameters={"threshold": 3.0, "min_samples": 5, "window_days": 30},
        is_active=True,
    )
    rule = ZScoreRule(rule_entity)

    # Only 2 recent transactions exist in the 30-day window, so min_samples=5 is NOT met
    new_tx = Transaction(
        transaction_ref=f"TX-NEW-{uuid.uuid4().hex[:6]}",
        account_id=account,
        amount=Decimal("9999.00"),
        currency="USD",
        category="GENERAL",
        occurred_at=base_time,
    )
    assert rule.evaluate(new_tx, db_session) is None


def test_api_statistical_rule_lifecycle_and_detection(client) -> None:
    """Integration test: create a STATISTICAL rule via API and verify anomaly generation."""
    account = f"ACC-API-STAT-{uuid.uuid4().hex[:6]}"
    base_time = datetime(2026, 9, 16, 10, 0, 0, tzinfo=UTC)

    # 1. Create active STATISTICAL rule
    rule_res = client.post(
        "/api/v1/rules",
        json={
            "name": f"API Z-Score Rule {uuid.uuid4().hex[:6]}",
            "description": "Flags spending statistical anomalies",
            "rule_type": "STATISTICAL",
            "severity": "HIGH",
            "parameters": {
                "threshold": 2.5,
                "min_samples": 5,
                "window_days": 30,
            },
        },
    )
    assert rule_res.status_code == 201, rule_res.text
    rule_id = rule_res.json()["id"]

    # 2. Ingest 5 baseline transactions of ~$100
    for i in range(5):
        resp = client.post(
            "/api/v1/transactions",
            json={
                "transaction_ref": f"TX-API-BASE-{i}-{uuid.uuid4().hex[:6]}",
                "account_id": account,
                "amount": 100.00 + (i * 2.0),  # 100, 102, 104, 106, 108
                "currency": "USD",
                "category": "SUPPLIES",
                "occurred_at": (base_time - timedelta(days=5 - i)).isoformat(),
            },
        )
        assert resp.status_code == 201
        assert resp.json()["anomalies_detected"] == 0

    # 3. Ingest 6th transaction with massive amount ($1,500.00)
    outlier_resp = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": f"TX-API-OUTLIER-{uuid.uuid4().hex[:6]}",
            "account_id": account,
            "amount": 1500.00,
            "currency": "USD",
            "category": "SUPPLIES",
            "occurred_at": base_time.isoformat(),
        },
    )
    assert outlier_resp.status_code == 201
    outlier_data = outlier_resp.json()
    assert outlier_data["anomalies_detected"] == 1
    assert outlier_data["anomalies"][0]["rule_id"] == rule_id
    assert outlier_data["anomalies"][0]["severity"] == "HIGH"

    # 4. Fetch the anomaly via triage API to verify persistent record
    anomaly_id = outlier_data["anomalies"][0]["id"]
    anom_resp = client.get(f"/api/v1/anomalies/{anomaly_id}")
    assert anom_resp.status_code == 200
    anom_data = anom_resp.json()
    assert anom_data["detection_method"] == "STATISTICAL"
    assert anom_data["details"]["z_score"] > 2.5
    assert anom_data["details"]["sample_count"] == 5
    assert anom_data["details"]["rolling_mean"] == 104.0


def test_api_statistical_rule_validation_errors(client) -> None:
    """Verifies that invalid parameters for STATISTICAL rules return HTTP 400."""
    # Negative threshold
    res = client.post(
        "/api/v1/rules",
        json={
            "name": f"Bad Rule {uuid.uuid4().hex[:6]}",
            "rule_type": "STATISTICAL",
            "severity": "HIGH",
            "parameters": {"threshold": -2.0},
        },
    )
    assert res.status_code == 400
    assert "threshold" in res.json()["detail"].lower()

    # min_samples < 2
    res2 = client.post(
        "/api/v1/rules",
        json={
            "name": f"Bad Rule {uuid.uuid4().hex[:6]}",
            "rule_type": "STATISTICAL",
            "severity": "HIGH",
            "parameters": {"min_samples": 1},
        },
    )
    assert res2.status_code == 400
    assert "min_samples" in res2.json()["detail"].lower()

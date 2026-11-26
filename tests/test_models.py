import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.constants import AnomalyStatus, DetectionMethod, FeedbackDecision, RuleType, Severity
from src.database import Base
from src.models.anomaly import Anomaly
from src.models.feedback import AnomalyFeedback
from src.models.rule import Rule
from src.models.transaction import Transaction


def test_table_metadata_and_indexes() -> None:
    """Verifies that all 4 models are properly registered in Base metadata with expected indexes."""
    tables = Base.metadata.tables

    assert "transactions" in tables
    assert "rules" in tables
    assert "anomalies" in tables
    assert "anomaly_feedback" in tables

    # Check transactions table indexes & constraints
    tx_table = tables["transactions"]
    tx_index_names = {idx.name for idx in tx_table.indexes}
    assert "ix_transactions_account_occurred" in tx_index_names
    assert "ix_transactions_account_amount" in tx_index_names
    assert "ix_transactions_occurred_at" in tx_index_names

    # Check rules table indexes
    rules_table = tables["rules"]
    rule_index_names = {idx.name for idx in rules_table.indexes}
    assert "ix_rules_type_active" in rule_index_names

    # Check anomalies table indexes
    anomalies_table = tables["anomalies"]
    anomaly_index_names = {idx.name for idx in anomalies_table.indexes}
    assert "ix_anomalies_status_detected" in anomaly_index_names
    assert "ix_anomalies_account_detected" in anomaly_index_names
    assert "ix_anomalies_rule_status" in anomaly_index_names
    assert "ix_anomalies_transaction_id" in anomaly_index_names

    # Check anomaly_feedback indexes
    feedback_table = tables["anomaly_feedback"]
    feedback_index_names = {idx.name for idx in feedback_table.indexes}
    assert "ix_feedback_anomaly_id" in feedback_index_names


def test_transaction_creation_and_defaults(db_session: Session) -> None:
    """Verifies creating a valid transaction with defaults and metadata."""
    now = datetime.now(UTC)
    txn = Transaction(
        transaction_ref="TXN-UNIT-001",
        account_id="ACC-100",
        amount=Decimal("150.75"),
        category="TRAVEL",
        merchant_name="Airlines Corp",
        metadata={"ip_address": "127.0.0.1", "device": "mobile"},
        occurred_at=now,
    )

    db_session.add(txn)
    db_session.commit()
    db_session.refresh(txn)

    assert isinstance(txn.id, uuid.UUID)
    assert txn.transaction_ref == "TXN-UNIT-001"
    assert txn.account_id == "ACC-100"
    assert txn.amount == Decimal("150.75")
    assert txn.currency == "USD"
    assert txn.category == "TRAVEL"
    assert txn.merchant_name == "Airlines Corp"
    assert txn.metadata_json == {"ip_address": "127.0.0.1", "device": "mobile"}
    assert txn.metadata_dict == {"ip_address": "127.0.0.1", "device": "mobile"}
    assert txn.created_at is not None
    assert "<Transaction" in repr(txn)


def test_transaction_unique_ref_constraint(db_session: Session) -> None:
    """Verifies that duplicate transaction_ref values violate uniqueness constraint."""
    now = datetime.now(UTC)
    txn1 = Transaction(
        transaction_ref="TXN-DUP-001",
        account_id="ACC-101",
        amount=Decimal("50.00"),
        category="GENERAL",
        occurred_at=now,
    )
    db_session.add(txn1)
    db_session.commit()

    txn2 = Transaction(
        transaction_ref="TXN-DUP-001",
        account_id="ACC-102",
        amount=Decimal("75.00"),
        category="GENERAL",
        occurred_at=now,
    )
    db_session.add(txn2)

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_transaction_negative_amount_check_constraint(db_session: Session) -> None:
    """Verifies that negative amount violates CheckConstraint(amount >= 0)."""
    now = datetime.now(UTC)
    txn = Transaction(
        transaction_ref="TXN-NEG-001",
        account_id="ACC-103",
        amount=Decimal("-10.00"),
        category="GENERAL",
        occurred_at=now,
    )
    db_session.add(txn)

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_rule_creation_and_uniqueness(db_session: Session) -> None:
    """Verifies rule creation, defaults, and name uniqueness constraint."""
    rule1 = Rule(
        name="High Value Spend",
        description="Flags spend exceeding $10,000",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 10000.0, "category": "SOFTWARE"},
    )
    db_session.add(rule1)
    db_session.commit()
    db_session.refresh(rule1)

    assert isinstance(rule1.id, uuid.UUID)
    assert rule1.is_active is True
    assert rule1.parameters == {"max_amount": 10000.0, "category": "SOFTWARE"}
    assert rule1.created_at is not None
    assert rule1.updated_at is not None
    assert "<Rule" in repr(rule1)

    # Attempt duplicate rule name
    rule2 = Rule(
        name="High Value Spend",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 5000.0},
    )
    db_session.add(rule2)

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_anomaly_lifecycle_and_relationships(db_session: Session) -> None:
    """Verifies anomaly persistence and bidirectional relationships with Transaction and Rule."""
    now = datetime.now(UTC)
    txn = Transaction(
        transaction_ref="TXN-ANOM-001",
        account_id="ACC-200",
        amount=Decimal("15000.00"),
        category="SOFTWARE",
        occurred_at=now,
    )
    rule = Rule(
        name="Software Limit",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 10000.0},
    )
    db_session.add_all([txn, rule])
    db_session.commit()

    anomaly = Anomaly(
        transaction_id=txn.id,
        rule_id=rule.id,
        account_id=txn.account_id,
        severity=Severity.HIGH.value,
        detection_method=DetectionMethod.RULE.value,
        status=AnomalyStatus.OPEN.value,
        details={"threshold": 10000.0, "actual": 15000.0, "delta": 5000.0},
    )
    db_session.add(anomaly)
    db_session.commit()
    db_session.refresh(anomaly)

    assert isinstance(anomaly.id, uuid.UUID)
    assert anomaly.transaction.id == txn.id
    assert anomaly.rule is not None
    assert anomaly.rule.id == rule.id
    assert len(txn.anomalies) == 1
    assert txn.anomalies[0].id == anomaly.id
    assert len(rule.anomalies) == 1
    assert rule.anomalies[0].id == anomaly.id
    assert "<Anomaly" in repr(anomaly)


def test_anomaly_feedback_lifecycle(db_session: Session) -> None:
    """Verifies anomaly feedback creation, defaults, and relationship with Anomaly."""
    now = datetime.now(UTC)
    txn = Transaction(
        transaction_ref="TXN-FB-001",
        account_id="ACC-300",
        amount=Decimal("500.00"),
        category="RETAIL",
        occurred_at=now,
    )
    db_session.add(txn)
    db_session.commit()

    anomaly = Anomaly(
        transaction_id=txn.id,
        account_id=txn.account_id,
        severity=Severity.MEDIUM.value,
        details={"reason": "Suspicious merchant"},
    )
    db_session.add(anomaly)
    db_session.commit()

    feedback = AnomalyFeedback(
        anomaly_id=anomaly.id,
        decision=FeedbackDecision.CONFIRMED.value,
        reviewer="analyst_alice",
        notes="Confirmed fraudulent activity after customer call.",
    )
    db_session.add(feedback)
    db_session.commit()
    db_session.refresh(feedback)

    assert isinstance(feedback.id, uuid.UUID)
    assert feedback.anomaly.id == anomaly.id
    assert feedback.reviewer == "analyst_alice"
    assert len(anomaly.feedback) == 1
    assert anomaly.feedback[0].id == feedback.id
    assert "<AnomalyFeedback" in repr(feedback)


def test_cascades_and_set_null_behavior(db_session: Session) -> None:
    """Verifies ON DELETE CASCADE for transactions/feedback and ON DELETE SET NULL for rules."""
    now = datetime.now(UTC)
    txn = Transaction(
        transaction_ref="TXN-CASCADE-001",
        account_id="ACC-400",
        amount=Decimal("999.00"),
        category="SERVICES",
        occurred_at=now,
    )
    rule = Rule(
        name="Temporary Rule",
        rule_type=RuleType.DUPLICATE.value,
        severity=Severity.LOW.value,
        parameters={"window_minutes": 5},
    )
    db_session.add_all([txn, rule])
    db_session.commit()

    anomaly = Anomaly(
        transaction_id=txn.id,
        rule_id=rule.id,
        account_id=txn.account_id,
        severity=Severity.LOW.value,
    )
    db_session.add(anomaly)
    db_session.commit()

    feedback = AnomalyFeedback(
        anomaly_id=anomaly.id,
        decision=FeedbackDecision.DISMISSED.value,
        notes="False positive",
    )
    db_session.add(feedback)
    db_session.commit()

    anomaly_id = anomaly.id
    feedback_id = feedback.id

    # 1. Delete rule: anomaly.rule_id should become NULL (SET NULL)
    db_session.delete(rule)
    db_session.commit()
    db_session.refresh(anomaly)
    assert anomaly.rule_id is None
    assert anomaly.rule is None

    # 2. Delete transaction: anomaly and associated feedback should be deleted (CASCADE)
    db_session.delete(txn)
    db_session.commit()

    assert db_session.get(Anomaly, anomaly_id) is None
    assert db_session.get(AnomalyFeedback, feedback_id) is None

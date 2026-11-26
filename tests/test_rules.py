from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session

from src.core.constants import RuleType, Severity
from src.models.rule import Rule
from src.models.transaction import Transaction
from src.rules.base import RuleEvaluationError
from src.rules.duplicate import DuplicateRule
from src.rules.engine import RuleEngine
from src.rules.frequency import FrequencyRule
from src.rules.threshold import ThresholdRule

# ─── THRESHOLD RULE TESTS ───────────────────────────────────────────────────


def test_threshold_rule_triggers_on_excess_amount(db_session: Session) -> None:
    """Verifies that a transaction exceeding max_amount triggers a threshold anomaly
    with exact deltas.
    """
    rule_model = Rule(
        name="High Spend",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 10000.00},
    )
    rule = ThresholdRule(rule_model)

    txn = Transaction(
        transaction_ref="TXN-TH-01",
        account_id="ACC-001",
        amount=Decimal("15420.50"),
        category="SOFTWARE",
        occurred_at=datetime.now(UTC),
    )

    result = rule.evaluate(txn, db_session)

    assert result is not None
    assert result.rule_type == RuleType.THRESHOLD.value
    assert result.severity == Severity.HIGH.value
    assert result.account_id == "ACC-001"
    assert result.details["threshold"] == 10000.00
    assert result.details["actual_amount"] == 15420.50
    assert result.details["difference"] == 5420.50


def test_threshold_rule_does_not_trigger_under_or_equal(db_session: Session) -> None:
    """Verifies that amounts less than or equal to threshold do not trigger an anomaly."""
    rule_model = Rule(
        name="High Spend",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 10000.00},
    )
    rule = ThresholdRule(rule_model)

    # Strictly less
    txn_less = Transaction(
        transaction_ref="TXN-TH-02",
        account_id="ACC-001",
        amount=Decimal("9999.99"),
        category="SOFTWARE",
        occurred_at=datetime.now(UTC),
    )
    assert rule.evaluate(txn_less, db_session) is None

    # Exactly equal
    txn_equal = Transaction(
        transaction_ref="TXN-TH-03",
        account_id="ACC-001",
        amount=Decimal("10000.00"),
        category="SOFTWARE",
        occurred_at=datetime.now(UTC),
    )
    assert rule.evaluate(txn_equal, db_session) is None


def test_threshold_rule_with_category_filter(db_session: Session) -> None:
    """Verifies that threshold rules with a category filter only evaluate matching categories."""
    rule_model = Rule(
        name="High Software Spend",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 5000.00, "category": "SOFTWARE"},
    )
    rule = ThresholdRule(rule_model)

    # Same amount, matching category -> triggers
    txn_matching = Transaction(
        transaction_ref="TXN-TH-04",
        account_id="ACC-001",
        amount=Decimal("6000.00"),
        category="software",  # Case-insensitive
        occurred_at=datetime.now(UTC),
    )
    result = rule.evaluate(txn_matching, db_session)
    assert result is not None
    assert result.details["category"] == "SOFTWARE"

    # Same amount, non-matching category -> ignored
    txn_non_matching = Transaction(
        transaction_ref="TXN-TH-05",
        account_id="ACC-001",
        amount=Decimal("6000.00"),
        category="TRAVEL",
        occurred_at=datetime.now(UTC),
    )
    assert rule.evaluate(txn_non_matching, db_session) is None


# ─── DUPLICATE RULE TESTS ───────────────────────────────────────────────────


def test_duplicate_rule_triggers_within_window(db_session: Session) -> None:
    """Verifies that sending two identical transactions within 10 minutes
    triggers duplicate anomaly.
    """
    rule_model = Rule(
        name="Duplicate Spend",
        rule_type=RuleType.DUPLICATE.value,
        severity=Severity.MEDIUM.value,
        parameters={"window_minutes": 10, "match_fields": ["account_id", "amount", "category"]},
    )
    rule = DuplicateRule(rule_model)

    base_time = datetime.now(UTC)

    # 1. First transaction persisted in DB
    txn_first = Transaction(
        transaction_ref="TXN-DUP-A",
        account_id="ACC-002",
        amount=Decimal("250.00"),
        category="SUBSCRIPTION",
        occurred_at=base_time,
    )
    db_session.add(txn_first)
    db_session.commit()

    # 2. Second transaction 3 minutes later
    txn_second = Transaction(
        transaction_ref="TXN-DUP-B",
        account_id="ACC-002",
        amount=Decimal("250.00"),
        category="SUBSCRIPTION",
        occurred_at=base_time + timedelta(minutes=3),
    )

    result = rule.evaluate(txn_second, db_session)
    assert result is not None
    assert result.rule_type == RuleType.DUPLICATE.value
    assert result.severity == Severity.MEDIUM.value
    assert result.details["matched_transaction_ref"] == "TXN-DUP-A"
    assert result.details["window_minutes"] == 10


def test_duplicate_rule_ignores_outside_window(db_session: Session) -> None:
    """Verifies that an identical transaction outside the time window does not trigger duplicate."""
    rule_model = Rule(
        name="Duplicate Spend",
        rule_type=RuleType.DUPLICATE.value,
        severity=Severity.MEDIUM.value,
        parameters={"window_minutes": 10},
    )
    rule = DuplicateRule(rule_model)

    base_time = datetime.now(UTC)

    txn_first = Transaction(
        transaction_ref="TXN-DUP-OLD",
        account_id="ACC-003",
        amount=Decimal("120.00"),
        category="DINING",
        occurred_at=base_time - timedelta(minutes=25),
    )
    db_session.add(txn_first)
    db_session.commit()

    txn_second = Transaction(
        transaction_ref="TXN-DUP-NEW",
        account_id="ACC-003",
        amount=Decimal("120.00"),
        category="DINING",
        occurred_at=base_time,
    )

    assert rule.evaluate(txn_second, db_session) is None


def test_duplicate_rule_ignores_different_fields(db_session: Session) -> None:
    """Verifies that a transaction within window with different amount or category
    does not trigger duplicate detection.
    """
    rule_model = Rule(
        name="Duplicate Spend",
        rule_type=RuleType.DUPLICATE.value,
        severity=Severity.MEDIUM.value,
        parameters={"window_minutes": 10},
    )
    rule = DuplicateRule(rule_model)

    base_time = datetime.now(UTC)

    txn_first = Transaction(
        transaction_ref="TXN-DIFF-1",
        account_id="ACC-004",
        amount=Decimal("300.00"),
        category="ELECTRONICS",
        occurred_at=base_time,
    )
    db_session.add(txn_first)
    db_session.commit()

    # Different amount
    txn_diff_amount = Transaction(
        transaction_ref="TXN-DIFF-2",
        account_id="ACC-004",
        amount=Decimal("350.00"),
        category="ELECTRONICS",
        occurred_at=base_time + timedelta(minutes=2),
    )
    assert rule.evaluate(txn_diff_amount, db_session) is None

    # Different category
    txn_diff_category = Transaction(
        transaction_ref="TXN-DIFF-3",
        account_id="ACC-004",
        amount=Decimal("300.00"),
        category="GROCERIES",
        occurred_at=base_time + timedelta(minutes=2),
    )
    assert rule.evaluate(txn_diff_category, db_session) is None


# ─── FREQUENCY RULE TESTS ───────────────────────────────────────────────────


def test_frequency_rule_triggers_on_sixth_rapid_transaction(db_session: Session) -> None:
    """Verifies that 6 transactions within 1 minute trigger a CRITICAL anomaly
    on the 6th transaction.
    """
    rule_model = Rule(
        name="Velocity Spike",
        rule_type=RuleType.FREQUENCY.value,
        severity=Severity.CRITICAL.value,
        parameters={"window_minutes": 1, "max_count": 5},
    )
    rule = FrequencyRule(rule_model)

    base_time = datetime.now(UTC)

    # Ingest 5 rapid transactions within 30 seconds
    for i in range(1, 6):
        txn = Transaction(
            transaction_ref=f"TXN-FREQ-ACC5-{i}",
            account_id="ACC-005",
            amount=Decimal("10.00"),
            category="RETAIL",
            occurred_at=base_time + timedelta(seconds=i * 5),
        )
        db_session.add(txn)
    db_session.commit()

    # The 6th incoming transaction occurs at 35 seconds
    txn_sixth = Transaction(
        transaction_ref="TXN-FREQ-ACC5-6",
        account_id="ACC-005",
        amount=Decimal("10.00"),
        category="RETAIL",
        occurred_at=base_time + timedelta(seconds=35),
    )

    result = rule.evaluate(txn_sixth, db_session)
    assert result is not None
    assert result.rule_type == RuleType.FREQUENCY.value
    assert result.severity == Severity.CRITICAL.value
    assert result.details["max_count"] == 5
    assert result.details["actual_count"] == 6


def test_frequency_rule_does_not_trigger_below_limit(db_session: Session) -> None:
    """Verifies that 5 transactions within 1 minute do not trigger anomaly (limit is 5)."""
    rule_model = Rule(
        name="Velocity Spike",
        rule_type=RuleType.FREQUENCY.value,
        severity=Severity.CRITICAL.value,
        parameters={"window_minutes": 1, "max_count": 5},
    )
    rule = FrequencyRule(rule_model)

    base_time = datetime.now(UTC)

    # 4 prior transactions in DB
    for i in range(1, 5):
        txn = Transaction(
            transaction_ref=f"TXN-FREQ-ACC6-{i}",
            account_id="ACC-006",
            amount=Decimal("10.00"),
            category="RETAIL",
            occurred_at=base_time + timedelta(seconds=i * 5),
        )
        db_session.add(txn)
    db_session.commit()

    # 5th transaction -> total is 5, does not exceed 5
    txn_fifth = Transaction(
        transaction_ref="TXN-FREQ-ACC6-5",
        account_id="ACC-006",
        amount=Decimal("10.00"),
        category="RETAIL",
        occurred_at=base_time + timedelta(seconds=25),
    )

    assert rule.evaluate(txn_fifth, db_session) is None


# ─── ENGINE ORCHESTRATION & FAIL-OPEN TESTS ─────────────────────────────────


def test_rule_engine_evaluates_multiple_active_rules(db_session: Session) -> None:
    """Verifies RuleEngine orchestrates evaluation across multiple active rules."""
    engine = RuleEngine(fail_open=True)

    base_time = datetime.now(UTC)

    # Create 2 active rules in database
    rule_thresh = Rule(
        name="Large Payment",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 500.00},
        is_active=True,
    )
    rule_dup = Rule(
        name="Duplicate Payment",
        rule_type=RuleType.DUPLICATE.value,
        severity=Severity.MEDIUM.value,
        parameters={"window_minutes": 10},
        is_active=True,
    )
    rule_inactive = Rule(
        name="Inactive Frequency",
        rule_type=RuleType.FREQUENCY.value,
        severity=Severity.LOW.value,
        parameters={"window_minutes": 5, "max_count": 1},
        is_active=False,
    )
    db_session.add_all([rule_thresh, rule_dup, rule_inactive])

    # Prior transaction for duplicate trigger
    prior_txn = Transaction(
        transaction_ref="TXN-ENG-PRIOR",
        account_id="ACC-ENG",
        amount=Decimal("1000.00"),
        category="SOFTWARE",
        occurred_at=base_time,
    )
    db_session.add(prior_txn)
    db_session.commit()

    # New transaction triggers BOTH threshold (1000 > 500) and duplicate (matching prior)
    new_txn = Transaction(
        transaction_ref="TXN-ENG-NEW",
        account_id="ACC-ENG",
        amount=Decimal("1000.00"),
        category="SOFTWARE",
        occurred_at=base_time + timedelta(minutes=1),
    )

    anomalies = engine.evaluate_transaction(new_txn, db_session)

    assert len(anomalies) == 2
    types = {a.rule_type for a in anomalies}
    assert RuleType.THRESHOLD.value in types
    assert RuleType.DUPLICATE.value in types


def test_rule_engine_fail_open_skips_broken_rule(db_session: Session) -> None:
    """Verifies that when fail_open=True, a faulty rule is logged and remaining rules still run."""
    engine = RuleEngine(fail_open=True)

    # Valid threshold rule
    valid_rule = Rule(
        name="Valid Threshold",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 100.00},
        is_active=True,
    )
    # Faulty rule
    broken_rule = Rule(
        name="Broken Rule",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.LOW.value,
        parameters={},  # Missing max_amount, will cause exception if mocked
        is_active=True,
    )

    mock_evaluator = MagicMock()
    mock_evaluator.evaluate.side_effect = RuntimeError("Simulated database timeout")

    # Patch create_evaluator for broken rule
    original_create = engine.create_evaluator

    def mock_create(r: Rule):
        if r.name == "Broken Rule":
            return mock_evaluator
        return original_create(r)

    engine.create_evaluator = mock_create  # type: ignore

    txn = Transaction(
        transaction_ref="TXN-FAIL-OPEN",
        account_id="ACC-TEST",
        amount=Decimal("200.00"),
        category="GENERAL",
        occurred_at=datetime.now(UTC),
    )

    # Should NOT raise, and should still evaluate valid_rule
    anomalies = engine.evaluate_transaction(txn, db_session, rules=[broken_rule, valid_rule])
    assert len(anomalies) == 1
    assert anomalies[0].rule_name == "Valid Threshold"


def test_rule_engine_fail_closed_raises_error(db_session: Session) -> None:
    """Verifies that when fail_open=False, a faulty rule raises RuleEvaluationError."""
    engine = RuleEngine(fail_open=False)

    broken_rule = Rule(
        id=uuid.uuid4(),
        name="Crashing Rule",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={},
        is_active=True,
    )

    mock_evaluator = MagicMock()
    mock_evaluator.evaluate.side_effect = RuntimeError("Fatal engine failure")
    engine.create_evaluator = MagicMock(return_value=mock_evaluator)  # type: ignore

    txn = Transaction(
        transaction_ref="TXN-FAIL-CLOSED",
        account_id="ACC-TEST",
        amount=Decimal("50.00"),
        category="GENERAL",
        occurred_at=datetime.now(UTC),
    )

    with pytest.raises(RuleEvaluationError) as exc_info:
        engine.evaluate_transaction(txn, db_session, rules=[broken_rule])

    assert "Crashing Rule" in str(exc_info.value)
    assert "Fatal engine failure" in str(exc_info.value)

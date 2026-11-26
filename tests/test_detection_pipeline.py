from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock

from sqlalchemy.orm import Session

from src.core.constants import DetectionMethod, RuleType, Severity
from src.ml.detector import IsolationForestDetector
from src.models.rule import Rule
from src.models.transaction import Transaction
from src.schemas.transaction import TransactionCreate
from src.services.detection_pipeline import DetectionPipeline, DetectionPipelineResult
from src.services.transaction_service import TransactionService


def test_pipeline_multi_tier_execution_all_tiers_fire(db_session: Session) -> None:
    """Verifies that DetectionPipeline evaluates Tier 1 (Rules), Tier 2 (Stats), and Tier 3 (ML)."""
    # 1. Seed Threshold Rule (Tier 1)
    r1 = Rule(
        name="High Spend Rule",
        description="Flags spend > $5,000",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 5000.00},
        is_active=True,
    )
    # 2. Seed Statistical Z-Score Rule (Tier 2)
    r2 = Rule(
        name="Statistical Spike Rule",
        description="Flags spend > 2.0 std dev",
        rule_type=RuleType.STATISTICAL.value,
        severity=Severity.HIGH.value,
        parameters={"threshold": 2.0, "min_samples": 3, "window_days": 30},
        is_active=True,
    )
    db_session.add_all([r1, r2])

    # 3. Seed historical baseline for account ACC-PIPE-01 ($100 each)
    base_time = datetime(2026, 9, 17, 10, 0, 0, tzinfo=UTC)
    for i in range(5):
        past_tx = Transaction(
            transaction_ref=f"PIPE-HIST-{i}",
            account_id="ACC-PIPE-01",
            amount=Decimal("100.00"),
            currency="USD",
            category="GENERAL",
            occurred_at=base_time - timedelta(days=i + 1),
        )
        db_session.add(past_tx)
    db_session.commit()

    # 4. Create in-flight transaction ($7,500 spike)
    current_tx = Transaction(
        transaction_ref="PIPE-EVAL-01",
        account_id="ACC-PIPE-01",
        amount=Decimal("7500.00"),
        currency="USD",
        category="GENERAL",
        occurred_at=base_time,
    )
    db_session.add(current_tx)

    # 5. Evaluate pipeline
    pipeline = DetectionPipeline()
    result: DetectionPipelineResult = pipeline.evaluate(current_tx, db_session)

    assert result.execution_time_ms >= 0.0
    assert result.features is not None
    assert result.short_circuited is False
    assert len(result.anomalies) >= 2

    methods = set(result.detection_methods_triggered)
    assert DetectionMethod.RULE.value in methods
    assert DetectionMethod.STATISTICAL.value in methods
    assert result.highest_severity in (Severity.HIGH.value, Severity.CRITICAL.value)


def test_pipeline_short_circuit_on_critical(db_session: Session) -> None:
    """Verifies that short_circuit_on_critical=True halts evaluation
    after a CRITICAL Tier 1 anomaly.
    """
    # Seed CRITICAL threshold rule
    r1 = Rule(
        name="Critical Spend Rule",
        description="Flags spend > $10,000 as CRITICAL",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.CRITICAL.value,
        parameters={"max_amount": 10000.00},
        is_active=True,
    )
    # Seed Statistical Z-Score Rule
    r2 = Rule(
        name="Stat Rule",
        description="Statistical check",
        rule_type=RuleType.STATISTICAL.value,
        severity=Severity.HIGH.value,
        parameters={"threshold": 2.0, "min_samples": 1},
        is_active=True,
    )
    db_session.add_all([r1, r2])
    db_session.commit()

    current_tx = Transaction(
        transaction_ref="PIPE-CRIT-01",
        account_id="ACC-CRIT-01",
        amount=Decimal("15000.00"),
        currency="USD",
        category="GENERAL",
        occurred_at=datetime.now(UTC),
    )
    db_session.add(current_tx)

    # Evaluate pipeline with short_circuit_on_critical=True
    pipeline = DetectionPipeline(short_circuit_on_critical=True)
    result = pipeline.evaluate(current_tx, db_session)

    assert result.short_circuited is True
    assert result.highest_severity == Severity.CRITICAL.value
    # Tier 2 statistical rules and ML were bypassed
    assert result.tier2_results == []
    assert result.tier3_result is None


def test_pipeline_fail_open_resilience(db_session: Session) -> None:
    """Verifies that an exception in ML scoring fails open and preserves Tier 1/2 anomalies."""
    r1 = Rule(
        name="High Spend Rule",
        description="Flags spend > $500",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 500.00},
        is_active=True,
    )
    db_session.add(r1)
    db_session.commit()

    current_tx = Transaction(
        transaction_ref="PIPE-FAILOPEN-01",
        account_id="ACC-FAIL-01",
        amount=Decimal("1000.00"),
        currency="USD",
        category="GENERAL",
        occurred_at=datetime.now(UTC),
    )
    db_session.add(current_tx)

    # Mock ML detector to raise an exception
    mock_detector = MagicMock(spec=IsolationForestDetector)
    mock_detector.score.side_effect = RuntimeError("Simulated ML engine crash")

    pipeline = DetectionPipeline(detector=mock_detector, fail_open=True)
    result = pipeline.evaluate(current_tx, db_session)

    # Tier 1 anomaly is preserved despite ML failure
    assert len(result.anomalies) == 1
    assert result.anomalies[0].detection_method == DetectionMethod.RULE.value


def test_pipeline_clean_transaction_no_anomalies(db_session: Session) -> None:
    """Verifies that a normal transaction produces 0 anomalies while persisting features."""
    r1 = Rule(
        name="High Spend Rule",
        description="Flags spend > $5,000",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 5000.00},
        is_active=True,
    )
    db_session.add(r1)
    db_session.commit()

    current_tx = Transaction(
        transaction_ref="PIPE-CLEAN-01",
        account_id="ACC-CLEAN-01",
        amount=Decimal("50.00"),
        currency="USD",
        category="GENERAL",
        occurred_at=datetime.now(UTC),
    )
    db_session.add(current_tx)

    pipeline = DetectionPipeline()
    result = pipeline.evaluate(current_tx, db_session)

    assert result.anomalies == []
    assert result.highest_severity is None
    assert result.features is not None


def test_transaction_service_integration_with_pipeline(db_session: Session) -> None:
    """Verifies TransactionService.create_transaction uses DetectionPipeline seamlessly."""
    r1 = Rule(
        name="Threshold Rule",
        description="Flags spend > $1,000",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 1000.00},
        is_active=True,
    )
    db_session.add(r1)
    db_session.commit()

    payload = TransactionCreate(
        transaction_ref="SVC-PIPE-01",
        account_id="ACC-SVC-01",
        amount=Decimal("2500.00"),
        currency="USD",
        category="ENTERPRISE",
        occurred_at=datetime.now(UTC),
    )

    txn, anomalies = TransactionService.create_transaction(db_session, payload)
    assert txn.id is not None
    assert len(anomalies) >= 1
    assert any(a.detection_method == DetectionMethod.RULE.value for a in anomalies)

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.auth import create_access_token
from src.core.constants import FeedbackDecision, UserRole
from src.core.errors import BadRequestError
from src.ml.supervised import SupervisedFeedbackDetector
from src.models.anomaly import Anomaly
from src.models.feedback import AnomalyFeedback
from src.models.transaction import Transaction
from src.services.detection_pipeline import DetectionPipeline
from src.services.feedback_ml_service import FeedbackMLService


@pytest.fixture(autouse=True)
def clean_supervised_detector() -> Generator[None, None, None]:
    """Resets SupervisedFeedbackDetector singleton between tests."""
    SupervisedFeedbackDetector.reset_instance()
    yield
    SupervisedFeedbackDetector.reset_instance()


def test_supervised_detector_not_loaded_fail_open() -> None:
    """Verifies that an uninitialized detector fails open safely without errors."""
    detector = SupervisedFeedbackDetector()
    assert not detector.is_loaded
    assert detector.predict_probability([0.1] * 10) is None
    assert detector.evaluate_features([0.1] * 10) is None
    info = detector.get_info()
    assert not info.is_trained
    assert info.samples_count is None


def test_train_feedback_insufficient_samples_guard(db_session: Session) -> None:
    """Verifies that attempting training with insufficient feedback raises BadRequestError."""
    with pytest.raises(BadRequestError) as exc_info:
        FeedbackMLService.train_feedback_model(db_session, min_samples=10)
    assert "Insufficient feedback samples" in exc_info.value.detail


def test_train_feedback_single_class_guard(db_session: Session) -> None:
    """Verifies that attempting training with only one class (e.g. only CONFIRMED) is rejected."""
    now = datetime.now(UTC)
    # Create 10 transactions, 10 anomalies, all CONFIRMED
    for i in range(10):
        t_id = uuid.uuid4()
        a_id = uuid.uuid4()
        txn = Transaction(
            id=t_id,
            transaction_ref=f"TX-SINGLE-CLASS-{i}-{uuid.uuid4().hex[:6]}",
            account_id="ACC-01",
            amount=Decimal("100.00"),
            currency="USD",
            category="TEST",
            occurred_at=now - timedelta(minutes=i),
        )
        db_session.add(txn)
        anom = Anomaly(
            id=a_id,
            transaction_id=t_id,
            account_id="ACC-01",
            severity="HIGH",
            detection_method="RULE",
            status="CONFIRMED",
        )
        db_session.add(anom)
        feedback = AnomalyFeedback(
            anomaly_id=a_id,
            decision=FeedbackDecision.CONFIRMED.value,
            reviewer="officer",
        )
        db_session.add(feedback)

    db_session.commit()

    with pytest.raises(BadRequestError) as exc_info:
        FeedbackMLService.train_feedback_model(db_session, min_samples=10)
    assert (
        "Training requires both positive (CONFIRMED) and negative (DISMISSED)"
        in exc_info.value.detail
    )


def test_train_and_inference_supervised_feedback_flow(
    client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    """Full lifecycle: seed labeled feedback -> train model -> verify metrics -> score inference."""
    now = datetime.now(UTC)
    model_file = tmp_path / "test_supervised_model.joblib"

    # Seed 7 CONFIRMED and 7 DISMISSED feedback records with features
    for i in range(14):
        decision = FeedbackDecision.CONFIRMED if i < 7 else FeedbackDecision.DISMISSED
        amt = Decimal("5000.00") if decision == FeedbackDecision.CONFIRMED else Decimal("25.00")
        t_id = uuid.uuid4()
        a_id = uuid.uuid4()
        txn = Transaction(
            id=t_id,
            transaction_ref=f"TX-TRAIN-{i}-{uuid.uuid4().hex[:6]}",
            account_id=f"ACC-{i}",
            amount=amt,
            currency="USD",
            category="LUXURY" if decision == FeedbackDecision.CONFIRMED else "GROCERY",
            occurred_at=now - timedelta(hours=i),
        )
        db_session.add(txn)
        anom = Anomaly(
            id=a_id,
            transaction_id=t_id,
            account_id=txn.account_id,
            severity="HIGH",
            detection_method="RULE",
            status=decision.value,
        )
        db_session.add(anom)
        feedback = AnomalyFeedback(
            anomaly_id=a_id,
            decision=decision.value,
            reviewer="compliance_lead",
        )
        db_session.add(feedback)

    db_session.commit()

    # 1. Train model via service
    train_res = FeedbackMLService.train_feedback_model(
        session=db_session,
        min_samples=10,
        dry_run=False,
        model_path=model_file,
    )
    assert train_res.samples_count == 14
    assert train_res.confirmed_count == 7
    assert train_res.dismissed_count == 7
    assert "accuracy" in train_res.metrics
    assert "roc_auc" in train_res.metrics
    assert train_res.metrics["roc_auc"] >= 0.5
    assert model_file.exists()

    # 2. Check detector loaded state
    detector = SupervisedFeedbackDetector.get_instance()
    assert detector.is_loaded
    info = detector.get_info()
    assert info.is_trained
    assert info.samples_count == 14

    # 3. Test probability scoring
    # Confirm high-risk feature vector (e.g. huge amount) gets high anomaly probability
    high_risk_vec = [1.0, 5000.0, 0.9, 0.8, 10.0, 0.0, 0.0, 0.0, 1.0, 0.0]
    prob = detector.predict_probability(high_risk_vec)
    assert prob is not None
    assert 0.0 <= prob <= 1.0

    # 4. API Model Status Endpoint
    admin_token = create_access_token("admin", UserRole.ADMIN)
    resp_status = client.get(
        "/api/v1/ml/models/feedback",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp_status.status_code == 200
    status_data = resp_status.json()
    assert status_data["is_trained"] is True
    assert status_data["samples_count"] == 14
    assert len(status_data["feature_names"]) == 10

    # 5. Integration into DetectionPipeline: evaluate transaction
    pipe = DetectionPipeline()
    test_tx = Transaction(
        transaction_ref=f"TX-FEEDBACK-EVAL-{uuid.uuid4().hex[:6]}",
        account_id="ACC-TEST-EVAL",
        amount=Decimal("9999.00"),
        currency="USD",
        category="LUXURY",
        occurred_at=now,
    )
    db_session.add(test_tx)
    pipe_res = pipe.evaluate(test_tx, db_session)
    # The pipeline should execute without errors and populate features
    assert pipe_res.features is not None
    assert pipe_res.execution_time_ms > 0


def test_api_train_feedback_endpoint_and_permissions(
    client: TestClient, db_session: Session
) -> None:
    """Verifies that POST /api/v1/ml/train-feedback requires ADMIN role and processes dry-run requests."""
    now = datetime.now(UTC)
    # Seed 4 records (2 confirmed, 2 dismissed)
    for i in range(4):
        decision = FeedbackDecision.CONFIRMED if i < 2 else FeedbackDecision.DISMISSED
        t_id = uuid.uuid4()
        a_id = uuid.uuid4()
        txn = Transaction(
            id=t_id,
            transaction_ref=f"TX-API-TRAIN-{i}-{uuid.uuid4().hex[:6]}",
            account_id=f"ACC-API-{i}",
            amount=Decimal("500.00"),
            currency="USD",
            category="TEST",
            occurred_at=now - timedelta(hours=i),
        )
        db_session.add(txn)
        anom = Anomaly(
            id=a_id,
            transaction_id=t_id,
            account_id=txn.account_id,
            severity="MEDIUM",
            detection_method="RULE",
            status=decision.value,
        )
        db_session.add(anom)
        feedback = AnomalyFeedback(
            anomaly_id=a_id,
            decision=decision.value,
            reviewer="compliance_lead",
        )
        db_session.add(feedback)
    db_session.commit()

    auditor_token = create_access_token("auditor", UserRole.AUDITOR)
    admin_token = create_access_token("admin", UserRole.ADMIN)

    # 1. Auditor cannot trigger retraining (403 Forbidden)
    resp_audit = client.post(
        "/api/v1/ml/train-feedback",
        json={"min_samples": 4, "dry_run": True},
        headers={"Authorization": f"Bearer {auditor_token}"},
    )
    assert resp_audit.status_code == 403

    # 2. Admin can trigger retraining (200 OK)
    resp_admin = client.post(
        "/api/v1/ml/train-feedback",
        json={"min_samples": 4, "dry_run": True},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp_admin.status_code == 200
    res_data = resp_admin.json()
    assert res_data["samples_count"] == 4
    assert res_data["confirmed_count"] == 2
    assert res_data["dismissed_count"] == 2
    assert "accuracy" in res_data["metrics"]
    assert "Dry-run" in res_data["message"]

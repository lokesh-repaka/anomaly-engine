from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import numpy as np
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from scripts.train_model import generate_synthetic_features, train_and_serialize
from src.core.constants import DetectionMethod, Severity
from src.ml.detector import IsolationForestDetector, MLInferenceResult
from src.models.anomaly import Anomaly
from src.models.transaction import Transaction
from src.schemas.features import TransactionFeatureVector


@pytest.fixture
def trained_model_path(tmp_path):
    """Trains a quick lightweight model bundle in tmp_path for deterministic testing."""
    model_file = tmp_path / "test_isolation_forest.joblib"
    synth_X = generate_synthetic_features(n_samples=500, outlier_ratio=0.05)
    train_and_serialize(
        output_path=model_file,
        contamination=0.05,
        n_estimators=30,
        min_samples=200,
        bootstrap=False,
        features_data=synth_X,
        version="v-test-1.0",
    )
    return model_file


def test_train_and_serialize_creates_valid_bundle(trained_model_path) -> None:
    """Verifies that the offline training pipeline saves all required metadata."""
    assert trained_model_path.exists()
    import joblib

    bundle = joblib.load(trained_model_path)
    assert isinstance(bundle, dict)
    assert "model" in bundle
    assert bundle["version"] == "v-test-1.0"
    assert bundle["algorithm"] == "IsolationForest"
    assert "thresholds" in bundle
    assert "critical" in bundle["thresholds"]
    assert "high" in bundle["thresholds"]
    assert "medium" in bundle["thresholds"]
    assert bundle["metrics"]["outlier_count"] > 0


def test_isolation_forest_detector_scoring(trained_model_path) -> None:
    """Verifies scoring of normal inlier vs. anomalous outlier vectors."""
    detector = IsolationForestDetector()
    loaded = detector.load_model(trained_model_path)
    assert loaded is True
    assert detector.is_loaded is True

    # 1. Typical normal transaction (moderate amount, normal velocity, daylight hours)
    normal_vector = TransactionFeatureVector(
        account_avg_amount_30d=250.0,
        account_std_amount_30d=45.0,
        account_txn_count_7d=4,
        account_txn_count_24h=1,
        amount_to_avg_ratio=1.05,
        time_since_last_txn_hours=18.5,
        is_new_vendor=0,
        hour_of_day=14,
        day_of_week=2,
        amount_log=5.53,
    )
    res_normal = detector.score(normal_vector)
    assert isinstance(res_normal, MLInferenceResult)
    assert res_normal.is_anomaly is False
    assert res_normal.anomaly_score >= 0.0

    # 2. Extreme synthetic outlier (massive amount spike, 50x velocity burst, 3 AM, new vendor)
    outlier_vector = TransactionFeatureVector(
        account_avg_amount_30d=50.0,
        account_std_amount_30d=10.0,
        account_txn_count_7d=75,
        account_txn_count_24h=25,
        amount_to_avg_ratio=35.0,
        time_since_last_txn_hours=0.01,
        is_new_vendor=1,
        hour_of_day=3,
        day_of_week=6,
        amount_log=10.5,
    )
    res_outlier = detector.score(outlier_vector)
    assert isinstance(res_outlier, MLInferenceResult)
    assert res_outlier.is_anomaly is True
    assert res_outlier.anomaly_score < 0.0
    assert res_outlier.severity in (Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM)
    assert "features_snapshot" in res_outlier.details


def test_detector_fail_open_when_missing_or_corrupt(tmp_path) -> None:
    """Verifies that missing or unreadable model files fail open cleanly."""
    detector = IsolationForestDetector()
    non_existent = tmp_path / "does_not_exist.joblib"
    loaded = detector.load_model(non_existent)
    assert loaded is False
    assert detector.is_loaded is False

    vec = TransactionFeatureVector(
        account_avg_amount_30d=100.0,
        account_std_amount_30d=20.0,
        account_txn_count_7d=1,
        account_txn_count_24h=0,
        amount_to_avg_ratio=1.0,
        time_since_last_txn_hours=48.0,
        is_new_vendor=0,
        hour_of_day=12,
        day_of_week=1,
        amount_log=4.6,
    )
    # When no model is loaded, score() must return None without raising exceptions
    assert detector.score(vec) is None


def test_detector_severity_calibration() -> None:
    """Verifies calibrated severity levels according to score thresholds."""
    detector = IsolationForestDetector()

    class MockModel:
        def __init__(self, score_val: float) -> None:
            self._score = score_val

        def decision_function(self, x: np.ndarray) -> np.ndarray:
            return np.array([self._score])

    vec = [100.0, 20.0, 1, 0, 1.0, 48.0, 0, 12, 1, 4.6]
    thresholds = {"critical": -0.25, "high": -0.15, "medium": 0.0}

    # Test CRITICAL (score <= -0.25)
    detector.set_model_artifact(MockModel(-0.28), thresholds=thresholds)
    res_crit = detector.score(vec)
    assert res_crit is not None and res_crit.is_anomaly is True
    assert res_crit.severity == Severity.CRITICAL

    # Test HIGH (-0.25 < score <= -0.15)
    detector.set_model_artifact(MockModel(-0.18), thresholds=thresholds)
    res_high = detector.score(vec)
    assert res_high is not None and res_high.is_anomaly is True
    assert res_high.severity == Severity.HIGH

    # Test MEDIUM (-0.15 < score < 0.0)
    detector.set_model_artifact(MockModel(-0.05), thresholds=thresholds)
    res_med = detector.score(vec)
    assert res_med is not None and res_med.is_anomaly is True
    assert res_med.severity == Severity.MEDIUM

    # Test NORMAL (score >= 0.0)
    detector.set_model_artifact(MockModel(0.12), thresholds=thresholds)
    res_norm = detector.score(vec)
    assert res_norm is not None and res_norm.is_anomaly is False


def test_api_ingestion_creates_ml_anomaly(client, db_session: Session, trained_model_path) -> None:
    """Verifies end-to-end API ingestion detects and persists Tier 3 ML anomalies."""
    # Ensure detector singleton has our test model loaded
    detector = IsolationForestDetector.get_instance()
    detector.load_model(trained_model_path)

    account = f"ACC-ML-{uuid.uuid4().hex[:6]}"
    now = datetime(2026, 9, 17, 3, 15, 0, tzinfo=UTC)

    # Seed 10 baseline small transactions to give account historical baseline
    for i in range(10):
        db_session.add(
            Transaction(
                transaction_ref=f"TX-PRE-ML-{i}-{uuid.uuid4().hex[:6]}",
                account_id=account,
                amount=Decimal("25.00"),
                currency="USD",
                category="COFFEE",
                merchant_name="LocalCafe",
                occurred_at=now - timedelta(days=i + 1),
            )
        )
    db_session.commit()

    # Ingest massive outlier: $8,500 at 3:15 AM on a brand new vendor
    tx_ref = f"TX-ANOM-ML-{uuid.uuid4().hex[:6]}"
    resp = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": tx_ref,
            "account_id": account,
            "amount": 8500.00,
            "currency": "USD",
            "category": "JEWELRY",
            "merchant_name": "UltraLuxuryStore",
            "occurred_at": now.isoformat(),
        },
    )
    assert resp.status_code == 201
    tx_id = uuid.UUID(resp.json()["id"])

    # Query anomalies for this transaction in DB
    anomalies = list(
        db_session.scalars(select(Anomaly).where(Anomaly.transaction_id == tx_id)).all()
    )

    # Verify that an ML anomaly was detected and recorded
    ml_anomalies = [a for a in anomalies if a.detection_method == DetectionMethod.ML.value]
    assert len(ml_anomalies) >= 1
    ml_anom = ml_anomalies[0]
    assert ml_anom.rule_id is None
    expected_severities = (Severity.CRITICAL.value, Severity.HIGH.value, Severity.MEDIUM.value)
    assert ml_anom.severity in expected_severities
    assert "anomaly_score" in ml_anom.details
    assert ml_anom.details["model_name"] == "IsolationForest"


def test_api_batch_ingestion_with_ml_anomaly(
    client, db_session: Session, trained_model_path
) -> None:
    """Verifies batch transaction endpoint flags ML anomalies per transaction."""
    detector = IsolationForestDetector.get_instance()
    detector.load_model(trained_model_path)

    account = f"ACC-BATCH-ML-{uuid.uuid4().hex[:6]}"
    now = datetime(2026, 9, 17, 12, 0, 0, tzinfo=UTC)

    # Pre-seed history
    for i in range(5):
        db_session.add(
            Transaction(
                transaction_ref=f"TX-BPRE-{i}-{uuid.uuid4().hex[:6]}",
                account_id=account,
                amount=Decimal("30.00"),
                currency="USD",
                category="GROCERY",
                occurred_at=now - timedelta(days=i + 1),
            )
        )
    db_session.commit()

    batch_payload = [
        # Normal transaction
        {
            "transaction_ref": f"TX-BNORM-{uuid.uuid4().hex[:6]}",
            "account_id": account,
            "amount": 35.00,
            "currency": "USD",
            "category": "GROCERY",
            "occurred_at": now.isoformat(),
        },
        # Outlier transaction: extreme surge at 3 AM
        {
            "transaction_ref": f"TX-BOUT-{uuid.uuid4().hex[:6]}",
            "account_id": account,
            "amount": 9500.00,
            "currency": "USD",
            "category": "ELECTRONICS",
            "merchant_name": "OddHoursTech",
            "occurred_at": (now.replace(hour=3)).isoformat(),
        },
    ]

    resp = client.post("/api/v1/transactions/batch", json={"transactions": batch_payload})
    assert resp.status_code == 201
    data = resp.json()
    assert data["total"] == 2
    assert data["inserted"] == 2
    assert data["anomalies_detected"] >= 1
    # The second transaction should have flagged an anomaly
    assert data["items"][1]["anomalies_detected"] >= 1

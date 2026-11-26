from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core.constants import FeedbackDecision
from src.core.errors import BadRequestError
from src.core.logging import get_logger
from src.ml.features import FeatureExtractor
from src.ml.supervised import (
    DEFAULT_SUPERVISED_MODEL_PATH,
    SupervisedFeedbackDetector,
)
from src.mlops.prometheus_metrics import MODEL_ACCURACY_GAUGE
from src.mlops.tracking import (
    log_mlflow_metrics,
    log_mlflow_model,
    log_mlflow_params,
    mlflow_run,
)
from src.models.anomaly import Anomaly
from src.models.features import TransactionFeatures
from src.models.feedback import AnomalyFeedback
from src.models.transaction import Transaction
from src.schemas.features import FEATURE_NAMES
from src.schemas.ml import SupervisedModelInfo, SupervisedTrainingResponse

logger = get_logger(__name__)


class FeedbackMLService:
    """Service orchestrating human feedback supervised model training and lifecycle (FR-905)."""

    @staticmethod
    def train_feedback_model(
        session: Session,
        min_samples: int = 10,
        dry_run: bool = False,
        model_path: str | Path | None = None,
    ) -> SupervisedTrainingResponse:
        """Trains a supervised classifier on compliance officer decisions (CONFIRMED/DISMISSED)."""
        # 1. Fetch all feedback records with joined anomaly, transaction, and features
        stmt = (
            select(AnomalyFeedback, Anomaly, Transaction)
            .join(Anomaly, AnomalyFeedback.anomaly_id == Anomaly.id)
            .join(Transaction, Anomaly.transaction_id == Transaction.id)
        )
        records = session.execute(stmt).all()

        if len(records) < min_samples:
            raise BadRequestError(
                f"Insufficient feedback samples ({len(records)} < {min_samples}). "
                "Triage additional anomalies before initiating supervised model training.",
                code="INSUFFICIENT_FEEDBACK_SAMPLES",
            )

        X_list: list[list[float]] = []
        y_list: list[int] = []
        confirmed_count = 0
        dismissed_count = 0

        # Cache existing feature vectors from DB
        tx_ids = [r[2].id for r in records]
        feat_stmt = select(TransactionFeatures).where(
            TransactionFeatures.transaction_id.in_(tx_ids)
        )
        features_map = {
            feat.transaction_id: feat.feature_vector for feat in session.scalars(feat_stmt).all()
        }

        extractor = FeatureExtractor()

        for feedback, _anomaly, tx in records:
            # Map decision to binary target: CONFIRMED = 1, DISMISSED = 0
            decision_val = str(feedback.decision).upper()
            if decision_val == FeedbackDecision.CONFIRMED.value:
                label = 1
                confirmed_count += 1
            elif decision_val == FeedbackDecision.DISMISSED.value:
                label = 0
                dismissed_count += 1
            else:
                continue

            # Retrieve or compute 10-D feature vector
            if tx.id in features_map:
                vec = features_map[tx.id]
            else:
                extracted = extractor.extract(tx, session)
                vec = extracted.to_list()

            X_list.append(vec)
            y_list.append(label)

        if len(X_list) < min_samples:
            raise BadRequestError(
                f"Valid labeled samples count ({len(X_list)}) is below threshold of {min_samples}.",
                code="INSUFFICIENT_FEEDBACK_SAMPLES",
            )

        unique_labels = set(y_list)
        if len(unique_labels) < 2:
            raise BadRequestError(
                "Training requires both positive (CONFIRMED) and negative (DISMISSED) feedback. "
                f"Found only labels: {list(unique_labels)}.",
                code="SINGLE_CLASS_FEEDBACK",
            )

        X = np.asarray(X_list, dtype=np.float64)
        y = np.asarray(y_list, dtype=np.int32)

        # 2. Train classifier (RandomForest for small/medium, HistGradientBoosting for larger)
        if len(X) < 50:
            clf = RandomForestClassifier(
                n_estimators=50,
                max_depth=5,
                random_state=42,
                class_weight="balanced",
            )
        else:
            clf = HistGradientBoostingClassifier(
                max_iter=100,
                max_depth=5,
                random_state=42,
                class_weight="balanced",
            )

        clf.fit(X, y)

        # 3. Compute in-sample / validation metrics
        preds = clf.predict(X)
        if hasattr(clf, "predict_proba"):
            prob_preds = clf.predict_proba(X)[:, 1]
            try:
                roc_auc = float(roc_auc_score(y, prob_preds))
            except Exception:
                roc_auc = 1.0
        else:
            prob_preds = preds
            roc_auc = 1.0

        metrics: dict[str, float] = {
            "accuracy": round(float(accuracy_score(y, preds)), 4),
            "precision": round(float(precision_score(y, preds, zero_division=0)), 4),
            "recall": round(float(recall_score(y, preds, zero_division=0)), 4),
            "f1": round(float(f1_score(y, preds, zero_division=0)), 4),
            "roc_auc": round(roc_auc, 4),
        }

        model_version = f"v{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
        trained_at = datetime.now(UTC)

        # 4. Serialize artifact if not dry run
        if not dry_run:
            target_path = Path(model_path or DEFAULT_SUPERVISED_MODEL_PATH)
            target_path.parent.mkdir(parents=True, exist_ok=True)

            bundle = {
                "model": clf,
                "version": model_version,
                "features": list(FEATURE_NAMES),
                "samples_count": len(X),
                "confirmed_count": confirmed_count,
                "dismissed_count": dismissed_count,
                "metrics": metrics,
                "trained_at": trained_at,
                "thresholds": {
                    "critical": 0.95,
                    "high": 0.85,
                    "medium": 0.70,
                },
            }
            joblib.dump(bundle, target_path)

            # Reload singleton detector
            detector = SupervisedFeedbackDetector.get_instance()
            detector.load_model(target_path)

            logger.info(
                "supervised_feedback_model_trained_and_persisted",
                model_version=model_version,
                samples=len(X),
                metrics=metrics,
            )

        # 5. MLflow Tracking & Prometheus Gauge Logging (MLOps Phase 1)
        settings = get_settings()
        with mlflow_run(
            experiment_name=settings.MLFLOW_EXPERIMENT_FEEDBACK,
            run_name=f"feedback-{model_version}",
            tags={"tier": "4", "dry_run": str(dry_run)},
        ):
            log_mlflow_params({
                "classifier": "RandomForest" if len(X) < 50 else "HistGBM",
                "samples_count": len(X),
                "confirmed_count": confirmed_count,
                "dismissed_count": dismissed_count,
                "feature_dim": X.shape[1],
            })
            log_mlflow_metrics(metrics)
            if not dry_run:
                log_mlflow_model(clf, artifact_path="feedback_model", registered_model_name="anomoly-feedback-classifier")
                MODEL_ACCURACY_GAUGE.labels(model_name="supervised_feedback", tier="4").set(metrics["accuracy"])

        return SupervisedTrainingResponse(
            model_version=model_version,
            samples_count=len(X),
            confirmed_count=confirmed_count,
            dismissed_count=dismissed_count,
            metrics=metrics,
            trained_at=trained_at,
            message="Supervised feedback classifier trained successfully."
            if not dry_run
            else "Dry-run validation complete. Model not written to disk.",
        )

    @staticmethod
    def get_model_status() -> SupervisedModelInfo:
        """Retrieves health, features, and metrics of active supervised feedback model."""
        detector = SupervisedFeedbackDetector.get_instance()
        return detector.get_info()

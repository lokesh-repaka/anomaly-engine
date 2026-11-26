from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core.constants import FeedbackDecision
from src.core.errors import BadRequestError
from src.core.logging import get_logger
from src.ml.features import FeatureExtractor
from src.ml.gbm_detector import GBMDetector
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
from src.schemas.ml_gbm import GBMFeatureImportanceItem, GBMModelInfo, GBMTrainingResponse

logger = get_logger(__name__)


class GBMService:
    """Service orchestrating Gradient Boosted Trees model training and cross-validation (Tier 5)."""

    @staticmethod
    def _instantiate_model(model_type: str, scale_pos_weight: float) -> tuple[Any, str]:
        """Instantiates the chosen or best available gradient boosting classifier."""
        chosen_type = model_type.lower()

        # Try XGBoost if requested or auto
        if chosen_type in ("xgboost", "auto"):
            try:
                import xgboost as xgb

                clf = xgb.XGBClassifier(
                    n_estimators=100,
                    max_depth=4,
                    learning_rate=0.08,
                    scale_pos_weight=scale_pos_weight,
                    eval_metric="logloss",
                    random_state=42,
                )
                return clf, "xgboost"
            except Exception as e:
                logger.info("xgboost_init_failed_falling_back", reason=str(e))
                if chosen_type == "xgboost":
                    pass  # Fall through to lightgbm/hist_gradient_boosting

        # Try LightGBM if requested or auto
        if chosen_type in ("lightgbm", "auto"):
            try:
                import lightgbm as lgb

                clf = lgb.LGBMClassifier(
                    n_estimators=100,
                    max_depth=4,
                    learning_rate=0.08,
                    is_unbalance=True,
                    random_state=42,
                    verbosity=-1,
                )
                return clf, "lightgbm"
            except Exception as e:
                logger.info("lightgbm_init_failed_falling_back", reason=str(e))

        # Robust standard fallback: scikit-learn's official HistGradientBoostingClassifier
        clf = HistGradientBoostingClassifier(
            max_iter=100,
            max_depth=4,
            learning_rate=0.08,
            class_weight="balanced",
            random_state=42,
        )
        return clf, "hist_gradient_boosting"

    @classmethod
    def train(
        cls,
        session: Session,
        min_samples: int = 10,
        model_type: str = "auto",
        dry_run: bool = False,
        model_path: str | Path | None = None,
    ) -> GBMTrainingResponse:
        """Trains a gradient boosting classifier on human feedback records."""
        settings = get_settings()

        # 1. Fetch feedback records joined with transactions
        stmt = (
            select(AnomalyFeedback, Anomaly, Transaction)
            .join(Anomaly, AnomalyFeedback.anomaly_id == Anomaly.id)
            .join(Transaction, Anomaly.transaction_id == Transaction.id)
        )
        records = session.execute(stmt).all()

        if len(records) < min_samples:
            raise BadRequestError(
                f"Insufficient feedback samples ({len(records)} < {min_samples}). "
                "Triage additional anomalies before initiating GBM model training.",
                code="INSUFFICIENT_FEEDBACK_SAMPLES",
            )

        X_list: list[list[float]] = []
        y_list: list[int] = []
        confirmed_count = 0
        dismissed_count = 0

        tx_ids = [r[2].id for r in records]
        feat_stmt = select(TransactionFeatures).where(
            TransactionFeatures.transaction_id.in_(tx_ids)
        )
        features_map = {
            feat.transaction_id: feat.feature_vector for feat in session.scalars(feat_stmt).all()
        }

        extractor = FeatureExtractor()

        for feedback, _anomaly, tx in records:
            decision_val = str(feedback.decision).upper()
            if decision_val == FeedbackDecision.CONFIRMED.value:
                label = 1
                confirmed_count += 1
            elif decision_val == FeedbackDecision.DISMISSED.value:
                label = 0
                dismissed_count += 1
            else:
                continue

            if tx.id in features_map:
                vec = features_map[tx.id]
            else:
                extracted = extractor.extract(tx, session)
                vec = extracted.to_list()

            X_list.append(vec)
            y_list.append(label)

        if len(X_list) < min_samples:
            raise BadRequestError(
                f"Valid labeled samples count ({len(X_list)}) is below required {min_samples}.",
                code="INSUFFICIENT_FEEDBACK_SAMPLES",
            )

        unique_labels = set(y_list)
        if len(unique_labels) < 2:
            raise BadRequestError(
                "GBM Training requires both positive (CONFIRMED) and negative "
                f"(DISMISSED) feedback. Found only labels: {list(unique_labels)}.",
                code="SINGLE_CLASS_FEEDBACK",
            )

        X = np.asarray(X_list, dtype=np.float64)
        y = np.asarray(y_list, dtype=np.int32)

        # 2. Imbalance ratio for scale_pos_weight
        num_pos = max(1, np.sum(y == 1))
        num_neg = max(1, np.sum(y == 0))
        scale_pos_weight = float(num_neg / num_pos)

        # 3. Stratified cross-validation
        n_splits = min(5, num_pos, num_neg)
        cv_metrics: dict[str, float] = {}
        if n_splits >= 2:
            skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
            cv_acc, cv_f1, cv_auc = [], [], []

            for train_idx, val_idx in skf.split(X, y):
                cv_clf, _ = cls._instantiate_model(model_type, scale_pos_weight)
                cv_clf.fit(X[train_idx], y[train_idx])
                val_preds = cv_clf.predict(X[val_idx])
                cv_acc.append(float(accuracy_score(y[val_idx], val_preds)))
                cv_f1.append(float(f1_score(y[val_idx], val_preds, zero_division=0)))
                if hasattr(cv_clf, "predict_proba"):
                    try:
                        val_probs = cv_clf.predict_proba(X[val_idx])[:, 1]
                        cv_auc.append(float(roc_auc_score(y[val_idx], val_probs)))
                    except Exception:
                        pass

            cv_metrics = {
                "cv_mean_accuracy": round(float(np.mean(cv_acc)), 4),
                "cv_mean_f1": round(float(np.mean(cv_f1)), 4),
                "cv_mean_roc_auc": round(float(np.mean(cv_auc)), 4) if cv_auc else 1.0,
            }

        # 4. Train final model on complete dataset
        clf, effective_type = cls._instantiate_model(model_type, scale_pos_weight)
        clf.fit(X, y)

        preds = clf.predict(X)
        if hasattr(clf, "predict_proba"):
            probs = clf.predict_proba(X)[:, 1]
            try:
                roc_auc = float(roc_auc_score(y, probs))
            except Exception:
                roc_auc = 1.0
        else:
            roc_auc = 1.0

        metrics: dict[str, float] = {
            "accuracy": round(float(accuracy_score(y, preds)), 4),
            "precision": round(float(precision_score(y, preds, zero_division=0)), 4),
            "recall": round(float(recall_score(y, preds, zero_division=0)), 4),
            "f1": round(float(f1_score(y, preds, zero_division=0)), 4),
            "roc_auc": round(roc_auc, 4),
        }

        # 5. Extract feature importances
        feature_names = list(FEATURE_NAMES)
        feature_importances: dict[str, float] = {}
        if hasattr(clf, "feature_importances_"):
            raw_importances = clf.feature_importances_
            total = float(np.sum(raw_importances)) or 1.0
            for name, imp in zip(feature_names, raw_importances, strict=False):
                feature_importances[name] = round(float(imp / total), 4)
        else:
            # Fallback uniform / permutation proxy
            for name in feature_names:
                feature_importances[name] = round(1.0 / len(feature_names), 4)

        model_version = f"gbm_{effective_type}_v{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
        trained_at = datetime.now(UTC)

        # 6. Serialize bundle
        if not dry_run:
            target_path = Path(model_path or settings.GBM_MODEL_PATH)
            target_path.parent.mkdir(parents=True, exist_ok=True)

            bundle = {
                "model": clf,
                "version": model_version,
                "model_type": effective_type,
                "features": feature_names,
                "samples_count": len(X),
                "confirmed_count": confirmed_count,
                "dismissed_count": dismissed_count,
                "metrics": metrics,
                "cv_metrics": cv_metrics,
                "feature_importances": feature_importances,
                "trained_at": trained_at,
                "thresholds": {
                    "critical": settings.GBM_CRITICAL_THRESHOLD,
                    "high": settings.GBM_HIGH_THRESHOLD,
                    "medium": settings.GBM_MEDIUM_THRESHOLD,
                },
            }
            joblib.dump(bundle, target_path)

            # Reload detector singleton
            detector = GBMDetector.get_instance()
            detector.load_model(target_path)

            logger.info(
                "gbm_model_trained_and_persisted",
                model_version=model_version,
                model_type=effective_type,
                samples=len(X),
                metrics=metrics,
            )

        # 7. MLflow Tracking & Prometheus Gauge Logging (MLOps Phase 1)
        with mlflow_run(
            experiment_name=settings.MLFLOW_EXPERIMENT_GBM,
            run_name=f"gbm-{effective_type}-{model_version}",
            tags={"tier": "5", "variant": effective_type, "dry_run": str(dry_run)},
        ):
            log_mlflow_params({
                "model_type": effective_type,
                "samples_count": len(X),
                "confirmed_count": confirmed_count,
                "dismissed_count": dismissed_count,
                "feature_count": len(feature_names),
            })
            log_mlflow_metrics(metrics)
            if cv_metrics:
                log_mlflow_metrics({f"cv_{k}": v for k, v in cv_metrics.items()})
            if not dry_run:
                log_mlflow_model(clf, artifact_path="gbm_model", registered_model_name="anomoly-gbm")
                MODEL_ACCURACY_GAUGE.labels(model_name=f"gbm_{effective_type}", tier="5").set(metrics["accuracy"])

        return GBMTrainingResponse(
            model_version=model_version,
            model_type=effective_type,
            samples_count=len(X),
            confirmed_count=confirmed_count,
            dismissed_count=dismissed_count,
            cv_metrics=cv_metrics,
            metrics=metrics,
            trained_at=trained_at,
            message=(
                f"GBM classifier ({effective_type}) trained successfully "
                f"with {len(X)} feedback samples."
            )
            if not dry_run
            else "Dry run completed successfully. Model not persisted.",
        )

    @staticmethod
    def get_model_status() -> GBMModelInfo:
        detector = GBMDetector.get_instance()
        return detector.get_info()

    @staticmethod
    def get_feature_importances() -> list[GBMFeatureImportanceItem]:
        detector = GBMDetector.get_instance()
        return detector.get_feature_importances()

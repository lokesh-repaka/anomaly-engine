from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from src.config import get_settings
from src.core.constants import Severity
from src.core.logging import get_logger
from src.schemas.features import FEATURE_NAMES
from src.schemas.ml_gbm import GBMFeatureImportanceItem, GBMModelInfo

logger = get_logger(__name__)


@dataclass(frozen=True)
class GBMInferenceResult:
    """Inference output from Gradient Boosted Decision Trees classifier (Tier 5)."""

    is_anomaly: bool
    risk_probability: float  # [0.0, 1.0]
    severity: Severity
    model_version: str
    model_type: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_version": self.model_version,
            "model_type": self.model_type,
            "risk_probability": round(self.risk_probability, 4),
            "is_anomaly": self.is_anomaly,
            "severity": self.severity.value,
            **self.details,
        }


class GBMDetector:
    """Thread-safe detector for real-time inference using Gradient Boosted Trees (Tier 5).

    Supports XGBoost, LightGBM, and scikit-learn HistGradientBoosting with seamless fallback.
    """

    _instance: GBMDetector | None = None
    _lock: threading.Lock = threading.Lock()

    def __init__(self) -> None:
        settings = get_settings()
        self._model: Any = None
        self._version: str = "none"
        self._model_type: str | None = None
        self._feature_names: list[str] = list(FEATURE_NAMES)
        self._samples_count: int | None = None
        self._confirmed_count: int | None = None
        self._dismissed_count: int | None = None
        self._metrics: dict[str, float] | None = None
        self._cv_metrics: dict[str, float] | None = None
        self._feature_importances: dict[str, float] | None = None
        self._last_trained_at: datetime | None = None
        self._critical_threshold: float = settings.GBM_CRITICAL_THRESHOLD
        self._high_threshold: float = settings.GBM_HIGH_THRESHOLD
        self._medium_threshold: float = settings.GBM_MEDIUM_THRESHOLD
        self._model_path: str = settings.GBM_MODEL_PATH
        self._model_lock: threading.Lock = threading.Lock()
        self._is_loaded: bool = False

    @classmethod
    def get_instance(cls) -> GBMDetector:
        """Retrieves or initializes the process-wide detector singleton."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    instance = cls()
                    instance.load_model()
                    cls._instance = instance
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Resets the singleton instance (for testing)."""
        with cls._lock:
            cls._instance = None

    def load_model(self, model_path: str | Path | None = None) -> bool:
        settings = get_settings()
        target_path = Path(model_path or self._model_path or settings.GBM_MODEL_PATH)

        with self._model_lock:
            if not target_path.exists():
                self._model = None
                self._is_loaded = False
                return False

            try:
                bundle = joblib.load(target_path)
                if isinstance(bundle, dict) and "model" in bundle:
                    self._model = bundle["model"]
                    self._version = bundle.get("version", "v1.0.0")
                    self._model_type = bundle.get("model_type", "gradient_boosting")
                    self._feature_names = bundle.get("features", list(FEATURE_NAMES))
                    self._samples_count = bundle.get("samples_count")
                    self._confirmed_count = bundle.get("confirmed_count")
                    self._dismissed_count = bundle.get("dismissed_count")
                    self._metrics = bundle.get("metrics")
                    self._cv_metrics = bundle.get("cv_metrics")
                    self._feature_importances = bundle.get("feature_importances")
                    self._last_trained_at = bundle.get("trained_at")
                    thresholds = bundle.get("thresholds", {})
                    self._critical_threshold = thresholds.get(
                        "critical", settings.GBM_CRITICAL_THRESHOLD
                    )
                    self._high_threshold = thresholds.get("high", settings.GBM_HIGH_THRESHOLD)
                    self._medium_threshold = thresholds.get("medium", settings.GBM_MEDIUM_THRESHOLD)
                else:
                    self._model = bundle
                    self._version = "v1.0.0"
                    self._model_type = "custom"

                self._is_loaded = True
                logger.info(
                    "gbm_model_loaded",
                    model_path=str(target_path),
                    version=self._version,
                    model_type=self._model_type,
                    samples_count=self._samples_count,
                )
                return True
            except Exception as e:
                logger.warning(
                    "gbm_model_load_failed",
                    model_path=str(target_path),
                    error=str(e),
                )
                self._model = None
                self._is_loaded = False
                return False

    def set_model_artifact(
        self,
        model: Any,
        version: str = "in_memory_v1",
        model_type: str = "xgboost",
        metrics: dict[str, float] | None = None,
        samples_count: int | None = None,
        feature_importances: dict[str, float] | None = None,
    ) -> None:
        """Sets model in memory directly for testing or dynamic loading."""
        with self._model_lock:
            self._model = model
            self._version = version
            self._model_type = model_type
            self._metrics = metrics or {}
            self._samples_count = samples_count
            self._feature_importances = feature_importances
            self._last_trained_at = datetime.now(UTC)
            self._is_loaded = True

    @property
    def is_loaded(self) -> bool:
        return self._is_loaded

    def get_info(self) -> GBMModelInfo:
        with self._model_lock:
            return GBMModelInfo(
                model_version=self._version,
                is_trained=self._is_loaded,
                model_type=self._model_type,
                samples_count=self._samples_count,
                confirmed_count=self._confirmed_count,
                dismissed_count=self._dismissed_count,
                cv_metrics=self._cv_metrics,
                metrics=self._metrics,
                feature_names=self._feature_names,
                feature_importances=self._feature_importances,
                last_trained_at=self._last_trained_at,
            )

    def get_feature_importances(self) -> list[GBMFeatureImportanceItem]:
        with self._model_lock:
            if not self._feature_importances:
                return []
            sorted_items = sorted(
                self._feature_importances.items(), key=lambda item: item[1], reverse=True
            )
            return [
                GBMFeatureImportanceItem(feature=k, importance=round(v, 4), rank=idx + 1)
                for idx, (k, v) in enumerate(sorted_items)
            ]

    def score(self, feature_values: list[float] | np.ndarray) -> GBMInferenceResult | None:
        """Evaluates transaction feature vector and returns probability and anomaly decision."""
        if not self._is_loaded or self._model is None:
            return None

        with self._model_lock:
            try:
                x = np.asarray(feature_values, dtype=np.float64).reshape(1, -1)

                # predict_proba
                if hasattr(self._model, "predict_proba"):
                    probs = self._model.predict_proba(x)
                    prob = float(probs[0][1]) if probs.shape[1] > 1 else float(probs[0][0])
                elif hasattr(self._model, "predict"):
                    raw = float(self._model.predict(x)[0])
                    prob = 1.0 / (1.0 + np.exp(-raw)) if (raw < 0 or raw > 1) else raw
                else:
                    return None

                is_anomaly = prob >= self._medium_threshold

                # Map probability to Severity
                if prob >= self._critical_threshold:
                    severity = Severity.CRITICAL
                elif prob >= self._high_threshold:
                    severity = Severity.HIGH
                elif prob >= self._medium_threshold:
                    severity = Severity.MEDIUM
                else:
                    severity = Severity.LOW

                # Top contributing features if importances exist
                top_features = []
                if self._feature_importances:
                    sorted_feats = sorted(
                        self._feature_importances.items(), key=lambda item: item[1], reverse=True
                    )
                    top_features = [f[0] for f in sorted_feats[:3]]

                return GBMInferenceResult(
                    is_anomaly=is_anomaly,
                    risk_probability=prob,
                    severity=severity,
                    model_version=self._version,
                    model_type=self._model_type or "gradient_boosting",
                    details={
                        "risk_probability": round(prob, 4),
                        "decision": "ANOMALY" if is_anomaly else "NORMAL",
                        "top_influential_features": top_features,
                        "thresholds_applied": {
                            "critical": self._critical_threshold,
                            "high": self._high_threshold,
                            "medium": self._medium_threshold,
                        },
                    },
                )
            except Exception as e:
                logger.error("gbm_inference_failed", error=str(e))
                return None

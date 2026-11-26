from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from src.config import get_settings
from src.core.constants import Severity
from src.core.logging import get_logger
from src.schemas.features import FEATURE_NAMES, TransactionFeatureVector

logger = get_logger(__name__)


@dataclass(frozen=True)
class MLInferenceResult:
    """Encapsulates the decision and metadata from an ML model inference."""

    is_anomaly: bool
    anomaly_score: float
    severity: Severity
    model_version: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serializes inference result into a JSON-compatible dictionary."""
        return {
            "model_version": self.model_version,
            "anomaly_score": self.anomaly_score,
            "is_anomaly": self.is_anomaly,
            "severity": self.severity.value,
            **self.details,
        }


class IsolationForestDetector:
    """Thread-safe singleton detector for real-time Isolation Forest inference (FR-902, FR-903).

    Evaluates 10-dimensional transaction feature vectors against a trained unsupervised
    Isolation Forest model in < 1ms, returning calibrated anomaly scores and severity.
    """

    _instance: IsolationForestDetector | None = None
    _lock: threading.Lock = threading.Lock()

    def __init__(self) -> None:
        self._model: Any = None
        self._version: str = "none"
        self._feature_names: list[str] = list(FEATURE_NAMES)
        self._critical_threshold: float = -0.20
        self._high_threshold: float = -0.10
        self._medium_threshold: float = 0.0
        self._model_lock: threading.Lock = threading.Lock()
        self._is_loaded: bool = False

    @classmethod
    def get_instance(cls) -> IsolationForestDetector:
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
        """Resets the singleton instance (primarily for isolated automated tests)."""
        with cls._lock:
            cls._instance = None

    def load_model(self, model_path: str | Path | None = None) -> bool:
        """Loads serialized model artifact from disk.

        Returns True if a model was successfully loaded, False otherwise.
        """
        settings = get_settings()
        target_path = Path(model_path or settings.ML_MODEL_PATH)

        with self._model_lock:
            if not target_path.exists():
                logger.info(
                    "ml_model_not_found_skipping",
                    model_path=str(target_path),
                    msg="ML detection in fail-open mode until a model is trained.",
                )
                self._model = None
                self._is_loaded = False
                return False

            try:
                bundle = joblib.load(target_path)
                if isinstance(bundle, dict) and "model" in bundle:
                    self._model = bundle["model"]
                    self._version = bundle.get("version", "v1.0.0")
                    self._feature_names = bundle.get("features", list(FEATURE_NAMES))
                    thresholds = bundle.get("thresholds", {})
                    self._critical_threshold = thresholds.get(
                        "critical", settings.ML_CRITICAL_THRESHOLD
                    )
                    self._high_threshold = thresholds.get("high", settings.ML_HIGH_THRESHOLD)
                    self._medium_threshold = thresholds.get("medium", 0.0)
                else:
                    self._model = bundle
                    self._version = "v1.0.0"
                    self._critical_threshold = settings.ML_CRITICAL_THRESHOLD
                    self._high_threshold = settings.ML_HIGH_THRESHOLD
                    self._medium_threshold = 0.0

                self._is_loaded = True
                logger.info(
                    "ml_model_loaded_successfully",
                    model_path=str(target_path),
                    version=self._version,
                    features_count=len(self._feature_names),
                )
                return True
            except Exception as e:
                logger.warning(
                    "ml_model_load_failed",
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
        thresholds: dict[str, float] | None = None,
    ) -> None:
        """Explicitly sets model in memory without requiring a file on disk (for testing)."""
        with self._model_lock:
            self._model = model
            self._version = version
            if thresholds:
                self._critical_threshold = thresholds.get("critical", -0.20)
                self._high_threshold = thresholds.get("high", -0.10)
                self._medium_threshold = thresholds.get("medium", 0.0)
            self._is_loaded = True

    @property
    def is_loaded(self) -> bool:
        """Whether a trained model is currently loaded in memory."""
        return self._is_loaded and self._model is not None

    def score(
        self,
        features: TransactionFeatureVector | list[float],
    ) -> MLInferenceResult | None:
        """Evaluates a 10-dimensional feature vector and returns an anomaly judgment.

        Returns None if ML detection is disabled or no model is loaded.
        """
        settings = get_settings()
        if not settings.ML_DETECTION_ENABLED:
            return None

        if not self.is_loaded:
            return None

        # Convert feature representation to numeric array
        if isinstance(features, TransactionFeatureVector):
            raw_array = features.to_array()
            feat_dict = features.to_dict()
        else:
            raw_array = [float(x) for x in features]
            feat_dict = dict(zip(self._feature_names, raw_array, strict=False))

        if len(raw_array) != len(self._feature_names):
            logger.warning(
                "ml_feature_dimension_mismatch",
                expected=len(self._feature_names),
                actual=len(raw_array),
            )
            return None

        try:
            x_input = np.array([raw_array], dtype=np.float64)
            # decision_function outputs values where lower/negative values indicate anomalies
            raw_score = float(self._model.decision_function(x_input)[0])
            rounded_score = round(raw_score, 4)

            # Decision threshold: negative score indicates an anomaly relative to offset_
            is_anomaly = rounded_score < self._medium_threshold

            if not is_anomaly:
                return MLInferenceResult(
                    is_anomaly=False,
                    anomaly_score=rounded_score,
                    severity=Severity.LOW,
                    model_version=self._version,
                    details={
                        "model_name": "IsolationForest",
                        "raw_score": rounded_score,
                    },
                )

            # Map anomaly score magnitude to severity
            if rounded_score <= self._critical_threshold:
                severity = Severity.CRITICAL
            elif rounded_score <= self._high_threshold:
                severity = Severity.HIGH
            else:
                severity = Severity.MEDIUM

            return MLInferenceResult(
                is_anomaly=True,
                anomaly_score=rounded_score,
                severity=severity,
                model_version=self._version,
                details={
                    "model_name": "IsolationForest",
                    "raw_score": rounded_score,
                    "threshold_applied": (
                        self._critical_threshold
                        if severity == Severity.CRITICAL
                        else (
                            self._high_threshold
                            if severity == Severity.HIGH
                            else self._medium_threshold
                        )
                    ),
                    "features_snapshot": feat_dict,
                },
            )
        except Exception as e:
            logger.warning("ml_inference_error", error=str(e))
            return None

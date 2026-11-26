from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from src.core.constants import Severity
from src.core.logging import get_logger
from src.schemas.features import FEATURE_NAMES
from src.schemas.ml import SupervisedModelInfo

logger = get_logger(__name__)

DEFAULT_SUPERVISED_MODEL_PATH = "artifacts/models/supervised_feedback_v1.joblib"


@dataclass(frozen=True)
class SupervisedInferenceResult:
    """Encapsulates the probability and decision from the human feedback-trained classifier."""

    is_anomaly: bool
    risk_probability: float  # [0.0, 1.0]
    severity: Severity
    model_version: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_version": self.model_version,
            "risk_probability": round(self.risk_probability, 4),
            "is_anomaly": self.is_anomaly,
            "severity": self.severity.value,
            **self.details,
        }


class SupervisedFeedbackDetector:
    """Thread-safe detector for real-time inference using human-labeled classifier (FR-905).

    Trained on compliance officer feedback decisions (CONFIRMED=1, DISMISSED=0)
    to suppress false positives and escalate confirmed anomalous patterns.
    """

    _instance: SupervisedFeedbackDetector | None = None
    _lock: threading.Lock = threading.Lock()

    def __init__(self) -> None:
        self._model: Any = None
        self._version: str = "none"
        self._feature_names: list[str] = list(FEATURE_NAMES)
        self._samples_count: int | None = None
        self._confirmed_count: int | None = None
        self._dismissed_count: int | None = None
        self._metrics: dict[str, float] | None = None
        self._last_trained_at: datetime | None = None
        self._critical_threshold: float = 0.95
        self._high_threshold: float = 0.85
        self._medium_threshold: float = 0.70
        self._model_lock: threading.Lock = threading.Lock()
        self._is_loaded: bool = False

    @classmethod
    def get_instance(cls) -> SupervisedFeedbackDetector:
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
        """Resets the singleton instance (for isolated testing)."""
        with cls._lock:
            cls._instance = None

    def load_model(self, model_path: str | Path | None = None) -> bool:
        target_path = Path(model_path or DEFAULT_SUPERVISED_MODEL_PATH)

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
                    self._feature_names = bundle.get("features", list(FEATURE_NAMES))
                    self._samples_count = bundle.get("samples_count")
                    self._confirmed_count = bundle.get("confirmed_count")
                    self._dismissed_count = bundle.get("dismissed_count")
                    self._metrics = bundle.get("metrics")
                    self._last_trained_at = bundle.get("trained_at")
                    thresholds = bundle.get("thresholds", {})
                    self._critical_threshold = thresholds.get("critical", 0.95)
                    self._high_threshold = thresholds.get("high", 0.85)
                    self._medium_threshold = thresholds.get("medium", 0.70)
                else:
                    self._model = bundle
                    self._version = "v1.0.0"

                self._is_loaded = True
                logger.info(
                    "supervised_feedback_model_loaded",
                    model_path=str(target_path),
                    version=self._version,
                    samples_count=self._samples_count,
                )
                return True
            except Exception as e:
                logger.warning(
                    "supervised_feedback_model_load_failed",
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
        metrics: dict[str, float] | None = None,
        samples_count: int | None = None,
    ) -> None:
        """Explicitly sets model in memory without requiring a file on disk (for testing)."""
        with self._model_lock:
            self._model = model
            self._version = version
            self._metrics = metrics or {}
            self._samples_count = samples_count
            self._last_trained_at = datetime.now(UTC)
            self._is_loaded = True

    @property
    def is_loaded(self) -> bool:
        return self._is_loaded

    def get_info(self) -> SupervisedModelInfo:
        return SupervisedModelInfo(
            model_version=self._version,
            is_trained=self._is_loaded,
            samples_count=self._samples_count,
            confirmed_count=self._confirmed_count,
            dismissed_count=self._dismissed_count,
            metrics=self._metrics,
            feature_names=self._feature_names,
            last_trained_at=self._last_trained_at,
        )

    def predict_probability(self, features: list[float] | np.ndarray) -> float | None:
        """Computes calibrated anomaly probability p in [0.0, 1.0] for class 1 (CONFIRMED)."""
        if not self._is_loaded or self._model is None:
            return None

        try:
            arr = np.asarray(features, dtype=np.float64)
            if arr.ndim == 1:
                arr = arr.reshape(1, -1)

            if hasattr(self._model, "predict_proba"):
                probs = self._model.predict_proba(arr)
                if probs.shape[1] >= 2:
                    return float(probs[0, 1])
                return float(probs[0, 0])
            elif hasattr(self._model, "decision_function"):
                score = float(self._model.decision_function(arr)[0])
                return float(1.0 / (1.0 + np.exp(-score)))
            else:
                pred = self._model.predict(arr)[0]
                return 1.0 if pred == 1 else 0.0
        except Exception as e:
            logger.warning("supervised_inference_failed", error=str(e))
            return None

    def evaluate_features(
        self, features: list[float] | np.ndarray
    ) -> SupervisedInferenceResult | None:
        """Full inference pipeline evaluating features into severity and alert decision."""
        prob = self.predict_probability(features)
        if prob is None:
            return None

        if prob >= self._critical_threshold:
            severity = Severity.CRITICAL
            is_anomaly = True
        elif prob >= self._high_threshold:
            severity = Severity.HIGH
            is_anomaly = True
        elif prob >= self._medium_threshold:
            severity = Severity.MEDIUM
            is_anomaly = True
        else:
            severity = Severity.LOW
            is_anomaly = False

        applied_thresh = (
            self._critical_threshold if severity == Severity.CRITICAL else self._high_threshold
        )
        return SupervisedInferenceResult(
            is_anomaly=is_anomaly,
            risk_probability=prob,
            severity=severity,
            model_version=self._version,
            details={
                "risk_probability": round(prob, 4),
                "threshold_applied": applied_thresh,
            },
        )

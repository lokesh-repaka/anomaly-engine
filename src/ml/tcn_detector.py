from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import torch
import torch.nn as nn
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core.constants import Severity
from src.core.logging import get_logger
from src.ml.sequence_builder import SEQUENCE_FEATURE_NAMES, AccountSequenceBuilder
from src.models.transaction import Transaction
from src.schemas.ml_tcn import TCNModelInfo

logger = get_logger(__name__)


class TemporalBlock(nn.Module):
    """Causal dilated 1D convolutional block with residual connection."""

    def __init__(
        self,
        in_channels: int,
        out_channels: int,
        kernel_size: int = 3,
        dilation: int = 1,
        dropout: float = 0.1,
    ) -> None:
        super().__init__()
        self.padding = (kernel_size - 1) * dilation
        self.conv1 = nn.Conv1d(
            in_channels, out_channels, kernel_size, dilation=dilation, padding=self.padding
        )
        self.relu = nn.ReLU()
        self.dropout = nn.Dropout(dropout)
        self.conv2 = nn.Conv1d(
            out_channels, out_channels, kernel_size, dilation=dilation, padding=self.padding
        )
        self.downsample = (
            nn.Conv1d(in_channels, out_channels, 1) if in_channels != out_channels else None
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x shape: (batch, channels, seq_len)
        out = self.conv1(x)
        if self.padding > 0:
            out = out[:, :, : -self.padding]  # Causal trim
        out = self.relu(out)
        out = self.dropout(out)

        out = self.conv2(out)
        if self.padding > 0:
            out = out[:, :, : -self.padding]  # Causal trim
        out = self.relu(out)
        out = self.dropout(out)

        res = x if self.downsample is None else self.downsample(x)
        return self.relu(out + res)


class TCNAnomalyDetector(nn.Module):
    """Temporal Convolutional Network for sequence and velocity attack detection."""

    def __init__(self, in_features: int = 5, num_channels: list[int] | None = None) -> None:
        super().__init__()
        channels = num_channels or [16, 32, 32]
        layers = []
        num_levels = len(channels)

        for i in range(num_levels):
            dilation_size = 2**i
            in_ch = in_features if i == 0 else channels[i - 1]
            out_ch = channels[i]
            layers.append(TemporalBlock(in_ch, out_ch, kernel_size=3, dilation=dilation_size))

        self.network = nn.Sequential(*layers)
        self.pool = nn.AdaptiveAvgPool1d(1)
        self.classifier = nn.Sequential(
            nn.Linear(channels[-1], 16),
            nn.ReLU(),
            nn.Linear(16, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # Input: (batch, seq_len, in_features) -> permute to (batch, in_features, seq_len)
        x_t = x.permute(0, 2, 1)
        features = self.network(x_t)
        pooled = self.pool(features).squeeze(-1)
        logits = self.classifier(pooled)
        return logits


@dataclass(frozen=True)
class TCNInferenceResult:
    """Inference output from Time-Series Temporal Convolutional Network (Tier 8)."""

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


class TCNDetector:
    """Thread-safe singleton for sequence and time-series anomaly detection (Tier 8)."""

    _instance: TCNDetector | None = None
    _lock: threading.Lock = threading.Lock()

    def __init__(self) -> None:
        settings = get_settings()
        self._model: TCNAnomalyDetector | None = None
        self._version: str = "none"
        self._seq_len: int = settings.TCN_SEQUENCE_LENGTH
        self._accounts_trained: int | None = None
        self._sequences_count: int | None = None
        self._metrics: dict[str, float] | None = None
        self._last_trained_at: datetime | None = None
        self._critical_threshold: float = settings.TCN_CRITICAL_THRESHOLD
        self._high_threshold: float = settings.TCN_HIGH_THRESHOLD
        self._model_path: str = settings.TCN_MODEL_PATH
        self._model_lock: threading.Lock = threading.Lock()
        self._is_loaded: bool = False

    @classmethod
    def get_instance(cls) -> TCNDetector:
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
        target_path = Path(model_path or self._model_path or settings.TCN_MODEL_PATH)

        with self._model_lock:
            if not target_path.exists():
                self._model = None
                self._is_loaded = False
                return False

            try:
                checkpoint = torch.load(target_path, map_location="cpu", weights_only=False)
                self._seq_len = checkpoint.get("seq_len", settings.TCN_SEQUENCE_LENGTH)
                model = TCNAnomalyDetector(in_features=len(SEQUENCE_FEATURE_NAMES))
                model.load_state_dict(checkpoint["state_dict"])
                model.eval()

                self._model = model
                self._version = checkpoint.get("version", "v1.0.0")
                self._accounts_trained = checkpoint.get("accounts_trained")
                self._sequences_count = checkpoint.get("sequences_count")
                self._metrics = checkpoint.get("metrics")
                self._last_trained_at = checkpoint.get("trained_at")

                self._is_loaded = True
                logger.info(
                    "tcn_model_loaded",
                    model_path=str(target_path),
                    version=self._version,
                    seq_len=self._seq_len,
                    accounts_trained=self._accounts_trained,
                )
                return True
            except Exception as e:
                logger.warning(
                    "tcn_model_load_failed",
                    model_path=str(target_path),
                    error=str(e),
                )
                self._model = None
                self._is_loaded = False
                return False

    @property
    def is_loaded(self) -> bool:
        return self._is_loaded

    def get_info(self) -> TCNModelInfo:
        with self._model_lock:
            return TCNModelInfo(
                model_version=self._version,
                is_trained=self._is_loaded,
                seq_len=self._seq_len if self._is_loaded else None,
                accounts_trained=self._accounts_trained,
                sequences_count=self._sequences_count,
                metrics=self._metrics,
                last_trained_at=self._last_trained_at,
            )

    def score(self, transaction: Transaction, session: Session) -> TCNInferenceResult | None:
        """Evaluates transaction sequence context and returns temporal anomaly probability."""
        if not self._is_loaded or self._model is None:
            return None

        with self._model_lock:
            try:
                seq_arr = AccountSequenceBuilder.build_sequence_for_transaction(
                    transaction=transaction,
                    session=session,
                    seq_len=self._seq_len,
                )
                x_tensor = torch.from_numpy(seq_arr).unsqueeze(0).float()

                with torch.no_grad():
                    logit = self._model(x_tensor).item()
                    prob = float(torch.sigmoid(torch.tensor(logit)).item())

                is_anomaly = prob >= 0.70

                if prob >= self._critical_threshold:
                    severity = Severity.CRITICAL
                elif prob >= self._high_threshold:
                    severity = Severity.HIGH
                elif prob >= 0.70:
                    severity = Severity.MEDIUM
                else:
                    severity = Severity.LOW

                return TCNInferenceResult(
                    is_anomaly=is_anomaly,
                    risk_probability=prob,
                    severity=severity,
                    model_version=self._version,
                    details={
                        "risk_probability": round(prob, 4),
                        "decision": "ANOMALY" if is_anomaly else "NORMAL",
                        "sequence_length": self._seq_len,
                        "account_id": str(transaction.account_id),
                    },
                )
            except Exception as e:
                logger.error("tcn_inference_failed", error=str(e))
                return None

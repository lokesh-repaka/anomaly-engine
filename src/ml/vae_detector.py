from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
from sklearn.preprocessing import StandardScaler

from src.config import get_settings
from src.core.constants import Severity
from src.core.logging import get_logger
from src.schemas.features import FEATURE_NAMES
from src.schemas.ml_vae import VAEModelInfo

logger = get_logger(__name__)


class TransactionVAE(nn.Module):
    """PyTorch Variational Autoencoder for 10-D transaction features."""

    def __init__(self, input_dim: int = 10, latent_dim: int = 8) -> None:
        super().__init__()
        self.input_dim = input_dim
        self.latent_dim = latent_dim

        # Encoder
        self.encoder = nn.Sequential(
            nn.Linear(input_dim, 32),
            nn.LeakyReLU(0.1),
            nn.Linear(32, 16),
            nn.LeakyReLU(0.1),
        )
        self.fc_mu = nn.Linear(16, latent_dim)
        self.fc_logvar = nn.Linear(16, latent_dim)

        # Decoder
        self.decoder = nn.Sequential(
            nn.Linear(latent_dim, 16),
            nn.LeakyReLU(0.1),
            nn.Linear(16, 32),
            nn.LeakyReLU(0.1),
            nn.Linear(32, input_dim),
        )

    def encode(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        h = self.encoder(x)
        return self.fc_mu(h), self.fc_logvar(h)

    def reparameterize(self, mu: torch.Tensor, logvar: torch.Tensor) -> torch.Tensor:
        std = torch.exp(0.5 * logvar)
        eps = torch.randn_like(std)
        return mu + eps * std

    def decode(self, z: torch.Tensor) -> torch.Tensor:
        return self.decoder(z)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        mu, logvar = self.encode(x)
        z = self.reparameterize(mu, logvar)
        recon_x = self.decode(z)
        return recon_x, mu, logvar


@dataclass(frozen=True)
class VAEInferenceResult:
    """Inference output from Variational Autoencoder reconstruction (Tier 6)."""

    is_anomaly: bool
    reconstruction_error: float
    severity: Severity
    model_version: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_version": self.model_version,
            "reconstruction_error": round(self.reconstruction_error, 5),
            "is_anomaly": self.is_anomaly,
            "severity": self.severity.value,
            **self.details,
        }


class VAEDetector:
    """Thread-safe detector for unsupervised anomaly scoring via VAE reconstruction error (Tier 6)."""

    _instance: VAEDetector | None = None
    _lock: threading.Lock = threading.Lock()

    def __init__(self) -> None:
        settings = get_settings()
        self._model: TransactionVAE | None = None
        self._scaler: StandardScaler | None = None
        self._version: str = "none"
        self._samples_count: int | None = None
        self._latent_dim: int = settings.VAE_LATENT_DIM
        self._thresholds: dict[str, float] = {"p95": 1.0, "p97": 1.5, "p99": 2.5}
        self._final_loss: float | None = None
        self._last_trained_at: datetime | None = None
        self._model_path: str = settings.VAE_MODEL_PATH
        self._model_lock: threading.Lock = threading.Lock()
        self._is_loaded: bool = False

    @classmethod
    def get_instance(cls) -> VAEDetector:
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
        target_path = Path(model_path or self._model_path or settings.VAE_MODEL_PATH)

        with self._model_lock:
            if not target_path.exists():
                self._model = None
                self._is_loaded = False
                return False

            try:
                checkpoint = torch.load(target_path, map_location="cpu", weights_only=False)
                self._latent_dim = checkpoint.get("latent_dim", settings.VAE_LATENT_DIM)
                model = TransactionVAE(input_dim=len(FEATURE_NAMES), latent_dim=self._latent_dim)
                model.load_state_dict(checkpoint["state_dict"])
                model.eval()

                self._model = model
                self._scaler = checkpoint.get("scaler")
                self._version = checkpoint.get("version", "v1.0.0")
                self._samples_count = checkpoint.get("samples_count")
                self._thresholds = checkpoint.get(
                    "thresholds", {"p95": 1.0, "p97": 1.5, "p99": 2.5}
                )
                self._final_loss = checkpoint.get("final_loss")
                self._last_trained_at = checkpoint.get("trained_at")

                self._is_loaded = True
                logger.info(
                    "vae_model_loaded",
                    model_path=str(target_path),
                    version=self._version,
                    samples_count=self._samples_count,
                    thresholds=self._thresholds,
                )
                return True
            except Exception as e:
                logger.warning(
                    "vae_model_load_failed",
                    model_path=str(target_path),
                    error=str(e),
                )
                self._model = None
                self._is_loaded = False
                return False

    @property
    def is_loaded(self) -> bool:
        return self._is_loaded

    def get_info(self) -> VAEModelInfo:
        with self._model_lock:
            return VAEModelInfo(
                model_version=self._version,
                is_trained=self._is_loaded,
                samples_count=self._samples_count,
                latent_dim=self._latent_dim,
                thresholds=self._thresholds if self._is_loaded else None,
                final_loss=self._final_loss,
                last_trained_at=self._last_trained_at,
            )

    def encode_latent(self, feature_values: list[float] | np.ndarray) -> np.ndarray | None:
        """Returns the latent mean representation mu for the given feature vector."""
        if not self._is_loaded or self._model is None:
            return None
        with self._model_lock:
            try:
                x_raw = np.asarray(feature_values, dtype=np.float32).reshape(1, -1)
                x_norm = self._scaler.transform(x_raw) if self._scaler else x_raw
                x_tensor = torch.from_numpy(x_norm).float()
                with torch.no_grad():
                    mu, _ = self._model.encode(x_tensor)
                    return mu.squeeze(0).numpy()
            except Exception as e:
                logger.error("vae_encode_failed", error=str(e))
                return None

    def score(self, feature_values: list[float] | np.ndarray) -> VAEInferenceResult | None:
        """Evaluates transaction feature vector and returns reconstruction error and anomaly flag."""
        if not self._is_loaded or self._model is None:
            return None

        with self._model_lock:
            try:
                x_raw = np.asarray(feature_values, dtype=np.float32).reshape(1, -1)
                x_norm = self._scaler.transform(x_raw) if self._scaler else x_raw
                x_tensor = torch.from_numpy(x_norm).float()

                with torch.no_grad():
                    recon, _, _ = self._model(x_tensor)
                    mse_loss = nn.functional.mse_loss(recon, x_tensor, reduction="none")
                    error = float(mse_loss.sum(dim=-1).item())

                p95 = self._thresholds.get("p95", 1.0)
                p97 = self._thresholds.get("p97", 1.5)
                p99 = self._thresholds.get("p99", 2.5)

                is_anomaly = error >= p95

                if error >= p99:
                    severity = Severity.CRITICAL
                elif error >= p97:
                    severity = Severity.HIGH
                elif error >= p95:
                    severity = Severity.MEDIUM
                else:
                    severity = Severity.LOW

                # Identify which features had highest reconstruction error
                feat_errors = mse_loss.squeeze(0).numpy()
                ranked_idx = np.argsort(feat_errors)[::-1]
                top_features = [
                    FEATURE_NAMES[idx] for idx in ranked_idx[:3] if idx < len(FEATURE_NAMES)
                ]

                return VAEInferenceResult(
                    is_anomaly=is_anomaly,
                    reconstruction_error=error,
                    severity=severity,
                    model_version=self._version,
                    details={
                        "reconstruction_error": round(error, 4),
                        "decision": "ANOMALY" if is_anomaly else "NORMAL",
                        "top_reconstruction_discrepancies": top_features,
                        "thresholds_applied": self._thresholds,
                    },
                )
            except Exception as e:
                logger.error("vae_inference_failed", error=str(e))
                return None

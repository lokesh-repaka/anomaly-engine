from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class VAETrainingRequest(BaseModel):
    min_samples: int = Field(30, ge=10, description="Minimum transaction features required to train VAE")
    epochs: int = Field(60, ge=5, le=500, description="Number of training epochs")
    latent_dim: int = Field(8, ge=2, le=32, description="Dimension of latent bottleneck vector")
    learning_rate: float = Field(0.001, gt=0, le=0.1, description="Adam optimizer learning rate")
    dry_run: bool = Field(False, description="Validate dataset without saving model to disk")


class VAETrainingResponse(BaseModel):
    model_version: str
    samples_count: int
    epochs: int
    latent_dim: int
    final_loss: float
    reconstruction_mse: float
    thresholds: dict[str, float]  # p95, p97, p99
    trained_at: datetime
    message: str


class VAEModelInfo(BaseModel):
    model_version: str
    is_trained: bool
    samples_count: int | None = None
    latent_dim: int | None = None
    thresholds: dict[str, float] | None = None
    final_loss: float | None = None
    last_trained_at: datetime | None = None


class VAELatentPoint(BaseModel):
    account_id: str
    transaction_id: str
    x: float
    y: float
    reconstruction_error: float
    is_anomaly: bool


class VAELatentSpaceResponse(BaseModel):
    points: list[VAELatentPoint]
    threshold_p95: float
    threshold_p99: float

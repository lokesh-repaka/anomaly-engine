from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class SupervisedTrainingRequest(BaseModel):
    min_samples: int = Field(
        default=10, ge=4, description="Minimum labeled samples required to train"
    )
    dry_run: bool = Field(
        default=False,
        description="If true, computes validation metrics without overwriting model artifact",
    )


class SupervisedTrainingResponse(BaseModel):
    model_version: str = Field(..., description="Trained model version tag")
    samples_count: int = Field(..., description="Total training instances utilized")
    confirmed_count: int = Field(..., description="Positive anomaly examples (CONFIRMED)")
    dismissed_count: int = Field(..., description="Negative anomaly examples (DISMISSED)")
    metrics: dict[str, float] = Field(
        ..., description="Evaluation metrics (accuracy, roc_auc, f1, precision, recall)"
    )
    trained_at: datetime = Field(..., description="Timestamp of model completion")
    message: str = Field(..., description="Status summary message")


class SupervisedModelInfo(BaseModel):
    model_version: str = Field(..., description="Model version tag")
    is_trained: bool = Field(..., description="Whether a valid trained model bundle exists on disk")
    samples_count: int | None = Field(
        default=None, description="Number of feedback samples in last training"
    )
    confirmed_count: int | None = Field(
        default=None, description="Number of positive anomaly examples (CONFIRMED)"
    )
    dismissed_count: int | None = Field(
        default=None, description="Number of negative anomaly examples (DISMISSED)"
    )
    metrics: dict[str, float] | None = Field(
        default=None, description="Last recorded evaluation metrics"
    )
    feature_names: list[str] = Field(
        default_factory=list, description="Ordered feature columns used for inference"
    )
    last_trained_at: datetime | None = Field(default=None, description="Last training timestamp")

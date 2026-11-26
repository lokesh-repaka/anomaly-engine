from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class GBMTrainingRequest(BaseModel):
    min_samples: int = Field(10, ge=4, description="Minimum human feedback samples required to trigger training")
    model_type: Literal["auto", "xgboost", "lightgbm", "hist_gradient_boosting"] = Field(
        "auto", description="Gradient boosting engine to use"
    )
    dry_run: bool = Field(False, description="Validate dataset without saving model to disk")


class GBMTrainingResponse(BaseModel):
    model_version: str
    model_type: str
    samples_count: int
    confirmed_count: int
    dismissed_count: int
    cv_metrics: dict[str, float]
    metrics: dict[str, float]
    trained_at: datetime
    message: str


class GBMModelInfo(BaseModel):
    model_version: str
    is_trained: bool
    model_type: str | None = None
    samples_count: int | None = None
    confirmed_count: int | None = None
    dismissed_count: int | None = None
    cv_metrics: dict[str, float] | None = None
    metrics: dict[str, float] | None = None
    feature_names: list[str] = Field(default_factory=list)
    feature_importances: dict[str, float] | None = None
    last_trained_at: datetime | None = None


class GBMFeatureImportanceItem(BaseModel):
    feature: str
    importance: float
    rank: int

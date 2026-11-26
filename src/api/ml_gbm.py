from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.api.deps import get_db
from src.core.logging import get_logger
from src.schemas.ml_gbm import (
    GBMFeatureImportanceItem,
    GBMModelInfo,
    GBMTrainingRequest,
    GBMTrainingResponse,
)
from src.services.gbm_service import GBMService

logger = get_logger(__name__)

router = APIRouter(prefix="/ml/gbm", tags=["Tier 5 - Gradient Boosted Trees"])


@router.post(
    "/train",
    response_model=GBMTrainingResponse,
    status_code=status.HTTP_200_OK,
    summary="Train Gradient Boosted Trees model from human feedback (Tier 5)",
)
def train_gbm(
    request: GBMTrainingRequest = GBMTrainingRequest(),
    session: Session = Depends(get_db),
) -> GBMTrainingResponse:
    """Trains an XGBoost/LightGBM/HistGBM classifier using confirmed/dismissed human feedback decisions."""
    logger.info("gbm_training_requested", model_type=request.model_type, dry_run=request.dry_run)
    return GBMService.train(
        session=session,
        min_samples=request.min_samples,
        model_type=request.model_type,
        dry_run=request.dry_run,
    )


@router.get(
    "/status",
    response_model=GBMModelInfo,
    summary="Get active GBM model status and metrics",
)
def get_gbm_status() -> GBMModelInfo:
    """Returns training status, metrics, model version, and hyperparameters for Tier 5."""
    return GBMService.get_model_status()


@router.get(
    "/feature-importances",
    response_model=list[GBMFeatureImportanceItem],
    summary="Get ranked feature importances for GBM model",
)
def get_feature_importances() -> list[GBMFeatureImportanceItem]:
    """Returns top ranked features contributing to anomaly classification decisions."""
    return GBMService.get_feature_importances()

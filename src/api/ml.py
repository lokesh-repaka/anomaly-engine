from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.api.deps import get_db
from src.core.auth import AuthenticatedUser, require_roles
from src.core.constants import UserRole
from src.schemas.ml import (
    SupervisedModelInfo,
    SupervisedTrainingRequest,
    SupervisedTrainingResponse,
)
from src.services.feedback_ml_service import FeedbackMLService

router = APIRouter(prefix="/ml", tags=["Machine Learning & Continuous Training"])


@router.post(
    "/train-feedback",
    response_model=SupervisedTrainingResponse,
    status_code=status.HTTP_200_OK,
    summary="Train supervised model from human feedback (FR-905)",
    description=(
        "Collects compliance triage feedback labels (CONFIRMED=1, DISMISSED=0), joins them "
        "with historical 10-D transaction feature vectors, trains a supervised classifier, "
        "and publishes the model bundle for real-time inference."
    ),
)
def train_feedback_model(
    payload: SupervisedTrainingRequest,
    db: Annotated[Session, Depends(get_db)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles(UserRole.ADMIN))],
) -> SupervisedTrainingResponse:
    """Initiates supervised retraining on compliance feedback data."""
    return FeedbackMLService.train_feedback_model(
        session=db,
        min_samples=payload.min_samples,
        dry_run=payload.dry_run,
    )


@router.get(
    "/models/feedback",
    response_model=SupervisedModelInfo,
    status_code=status.HTTP_200_OK,
    summary="Get supervised feedback model status",
    description=(
        "Returns version metadata, feature columns, and evaluation metrics of the active "
        "supervised feedback model."
    ),
)
def get_feedback_model_status(
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER, UserRole.AUDITOR)),
    ],
) -> SupervisedModelInfo:
    """Retrieves metadata and evaluation statistics for the feedback-trained model."""
    return FeedbackMLService.get_model_status()

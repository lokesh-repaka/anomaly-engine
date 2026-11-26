from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.api.deps import get_db
from src.core.logging import get_logger
from src.schemas.ml_tcn import (
    TCNModelInfo,
    TCNTrainingRequest,
    TCNTrainingResponse,
)
from src.services.tcn_service import TCNService

logger = get_logger(__name__)

router = APIRouter(prefix="/ml/tcn", tags=["Tier 8 - Time-Series TCN"])


@router.post(
    "/train",
    response_model=TCNTrainingResponse,
    status_code=status.HTTP_200_OK,
    summary="Train Time-Series Temporal Convolutional Network (Tier 8)",
)
def train_tcn(
    request: TCNTrainingRequest = TCNTrainingRequest(),
    session: Session = Depends(get_db),
) -> TCNTrainingResponse:
    """Trains a 1D dilated causal convolutional network over rolling per-account transaction windows."""
    logger.info("tcn_training_requested", seq_len=request.seq_len, epochs=request.epochs)
    return TCNService.train(
        session=session,
        seq_len=request.seq_len,
        min_accounts=request.min_accounts,
        epochs=request.epochs,
        learning_rate=request.learning_rate,
        dry_run=request.dry_run,
    )


@router.get(
    "/status",
    response_model=TCNModelInfo,
    summary="Get active TCN model status",
)
def get_tcn_status() -> TCNModelInfo:
    """Returns training state, sequence length, accounts trained, and metrics."""
    return TCNService.get_model_status()

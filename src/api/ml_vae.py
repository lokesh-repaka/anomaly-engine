from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.api.deps import get_db
from src.core.logging import get_logger
from src.schemas.ml_vae import (
    VAELatentSpaceResponse,
    VAEModelInfo,
    VAETrainingRequest,
    VAETrainingResponse,
)
from src.services.vae_service import VAEService

logger = get_logger(__name__)

router = APIRouter(prefix="/ml/vae", tags=["Tier 6 - Variational Autoencoder"])


@router.post(
    "/train",
    response_model=VAETrainingResponse,
    status_code=status.HTTP_200_OK,
    summary="Train unsupervised Variational Autoencoder (Tier 6)",
)
def train_vae(
    request: VAETrainingRequest = VAETrainingRequest(),
    session: Session = Depends(get_db),
) -> VAETrainingResponse:
    """Trains a PyTorch VAE on transaction feature vectors without requiring human review labels."""
    logger.info("vae_training_requested", epochs=request.epochs, latent_dim=request.latent_dim)
    return VAEService.train(
        session=session,
        min_samples=request.min_samples,
        epochs=request.epochs,
        latent_dim=request.latent_dim,
        learning_rate=request.learning_rate,
        dry_run=request.dry_run,
    )


@router.get(
    "/status",
    response_model=VAEModelInfo,
    summary="Get active VAE model status and thresholds",
)
def get_vae_status() -> VAEModelInfo:
    """Returns training state, reconstruction loss percentiles (p95, p97, p99), and latent dim."""
    return VAEService.get_model_status()


@router.get(
    "/latent-space",
    response_model=VAELatentSpaceResponse,
    summary="Get 2D projected latent space scatter points",
)
def get_vae_latent_space(session: Session = Depends(get_db)) -> VAELatentSpaceResponse:
    """Returns 2D PCA projection of sample transaction embeddings for visualization."""
    return VAEService.get_latent_space(session=session)

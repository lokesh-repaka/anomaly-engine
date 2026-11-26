from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core.errors import BadRequestError
from src.core.logging import get_logger
from src.ml.features import FeatureExtractor
from src.ml.vae_detector import TransactionVAE, VAEDetector
from src.mlops.prometheus_metrics import MODEL_ACCURACY_GAUGE
from src.mlops.tracking import (
    log_mlflow_metrics,
    log_mlflow_model,
    log_mlflow_params,
    mlflow_run,
)
from src.models.features import TransactionFeatures
from src.models.transaction import Transaction
from src.schemas.features import FEATURE_NAMES
from src.schemas.ml_vae import (
    VAELatentPoint,
    VAELatentSpaceResponse,
    VAEModelInfo,
    VAETrainingResponse,
)

logger = get_logger(__name__)


class VAEService:
    """Service orchestrating PyTorch VAE training and latent space analysis (Tier 6)."""

    @classmethod
    def train(
        cls,
        session: Session,
        min_samples: int = 30,
        epochs: int = 60,
        latent_dim: int = 8,
        learning_rate: float = 0.001,
        dry_run: bool = False,
        model_path: str | Path | None = None,
    ) -> VAETrainingResponse:
        settings = get_settings()

        # 1. Fetch transaction features from DB (unsupervised - no labels needed!)
        features_stmt = select(TransactionFeatures)
        feature_records = session.scalars(features_stmt).all()

        X_list: list[list[float]] = [f.feature_vector for f in feature_records if f.feature_vector]

        # If stored features are fewer than min_samples, extract from raw transactions
        if len(X_list) < min_samples:
            tx_stmt = select(Transaction).limit(2000)
            transactions = session.scalars(tx_stmt).all()
            extractor = FeatureExtractor()
            X_list = []
            for tx in transactions:
                vec = extractor.extract(tx, session).to_list()
                X_list.append(vec)

        if len(X_list) < min_samples:
            raise BadRequestError(
                f"Insufficient transactions ({len(X_list)} < {min_samples}). "
                "Ingest additional transactions before training the unsupervised VAE model.",
                code="INSUFFICIENT_TRANSACTIONS",
            )

        X_raw = np.asarray(X_list, dtype=np.float32)

        # 2. Standardize features
        scaler = StandardScaler()
        X_norm = scaler.fit_transform(X_raw)

        # 3. Setup PyTorch model & optimizer
        torch.manual_seed(42)
        model = TransactionVAE(input_dim=len(FEATURE_NAMES), latent_dim=latent_dim)
        model.train()
        optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate, weight_decay=1e-5)

        dataset_tensor = torch.from_numpy(X_norm).float()
        batch_size = min(32, len(dataset_tensor))

        # 4. Training loop
        final_loss = 0.0
        final_mse = 0.0
        beta = 0.01  # beta-VAE balance for reconstruction fidelity

        for _epoch in range(epochs):
            permutation = torch.randperm(dataset_tensor.size(0))
            epoch_loss = 0.0
            epoch_mse = 0.0
            batches = 0

            for i in range(0, dataset_tensor.size(0), batch_size):
                indices = permutation[i : i + batch_size]
                batch_x = dataset_tensor[indices]

                optimizer.zero_grad()
                recon_x, mu, logvar = model(batch_x)

                mse = nn.functional.mse_loss(recon_x, batch_x, reduction="sum")
                # KL divergence: -0.5 * sum(1 + logvar - mu^2 - exp(logvar))
                kld = -0.5 * torch.sum(1 + logvar - mu.pow(2) - logvar.exp())
                loss = mse + beta * kld

                loss.backward()
                optimizer.step()

                epoch_loss += loss.item()
                epoch_mse += mse.item()
                batches += 1

            final_loss = epoch_loss / max(1, len(dataset_tensor))
            final_mse = epoch_mse / max(1, len(dataset_tensor))

        # 5. Evaluate reconstruction errors on full dataset to determine anomaly percentiles
        model.eval()
        with torch.no_grad():
            full_recon, _, _ = model(dataset_tensor)
            sample_errors = (
                nn.functional.mse_loss(full_recon, dataset_tensor, reduction="none")
                .sum(dim=-1)
                .numpy()
            )

        p95 = float(np.percentile(sample_errors, 95))
        p97 = float(np.percentile(sample_errors, 97))
        p99 = float(np.percentile(sample_errors, 99))
        thresholds = {"p95": round(p95, 4), "p97": round(p97, 4), "p99": round(p99, 4)}

        model_version = f"vae_v{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
        trained_at = datetime.now(UTC)

        # 6. Save artifact if not dry run
        if not dry_run:
            target_path = Path(model_path or settings.VAE_MODEL_PATH)
            target_path.parent.mkdir(parents=True, exist_ok=True)

            checkpoint = {
                "state_dict": model.state_dict(),
                "scaler": scaler,
                "version": model_version,
                "latent_dim": latent_dim,
                "samples_count": len(X_raw),
                "thresholds": thresholds,
                "final_loss": round(final_loss, 5),
                "reconstruction_mse": round(final_mse, 5),
                "trained_at": trained_at,
            }
            torch.save(checkpoint, target_path)

            # Reload singleton
            detector = VAEDetector.get_instance()
            detector.load_model(target_path)

            logger.info(
                "vae_model_trained_and_persisted",
                model_version=model_version,
                samples=len(X_raw),
                thresholds=thresholds,
            )

        # 6. MLflow Tracking & Prometheus Gauge Logging (MLOps Phase 1)
        with mlflow_run(
            experiment_name=settings.MLFLOW_EXPERIMENT_VAE,
            run_name=f"vae-{model_version}",
            tags={"tier": "6", "latent_dim": str(latent_dim), "dry_run": str(dry_run)},
        ):
            log_mlflow_params({
                "latent_dim": latent_dim,
                "epochs": epochs,
                "learning_rate": learning_rate,
                "samples_count": len(X_raw),
            })
            log_mlflow_metrics({
                "final_loss": round(final_loss, 5),
                "reconstruction_mse": round(final_mse, 5),
                **{f"threshold_{k}": v for k, v in thresholds.items()},
            })
            if not dry_run:
                log_mlflow_model(model, artifact_path="vae_model", registered_model_name="anomoly-vae", flavor="pytorch")
                MODEL_ACCURACY_GAUGE.labels(model_name="vae", tier="6").set(1.0 - min(1.0, final_mse))

        return VAETrainingResponse(
            model_version=model_version,
            samples_count=len(X_raw),
            epochs=epochs,
            latent_dim=latent_dim,
            final_loss=round(final_loss, 5),
            reconstruction_mse=round(final_mse, 5),
            thresholds=thresholds,
            trained_at=trained_at,
            message="Unsupervised Variational Autoencoder trained successfully."
            if not dry_run
            else "Dry run validation completed. Model not written to disk.",
        )

    @staticmethod
    def get_model_status() -> VAEModelInfo:
        detector = VAEDetector.get_instance()
        return detector.get_info()

    @staticmethod
    def get_latent_space(session: Session, limit: int = 100) -> VAELatentSpaceResponse:
        """Projects latent vectors to 2D for interactive visualization in the frontend."""
        detector = VAEDetector.get_instance()
        p95 = detector._thresholds.get("p95", 1.0)
        p99 = detector._thresholds.get("p99", 2.5)

        tx_stmt = select(Transaction).order_by(Transaction.occurred_at.desc()).limit(limit)
        transactions = session.scalars(tx_stmt).all()

        extractor = FeatureExtractor()
        raw_feats = []
        meta = []

        for tx in transactions:
            vec = extractor.extract(tx, session).to_list()
            raw_feats.append(vec)
            meta.append((str(tx.account_id), str(tx.id)))

        if not raw_feats or not detector.is_loaded:
            return VAELatentSpaceResponse(points=[], threshold_p95=p95, threshold_p99=p99)

        latent_vectors = []
        errors = []
        for vec in raw_feats:
            res = detector.score(vec)
            err = res.reconstruction_error if res else 0.0
            z = detector.encode_latent(vec)
            if z is not None:
                latent_vectors.append(z)
                errors.append(err)
            else:
                latent_vectors.append(np.zeros(detector._latent_dim))
                errors.append(0.0)

        Z = np.asarray(latent_vectors, dtype=np.float32)
        if Z.shape[1] > 2:
            pca = PCA(n_components=2, random_state=42)
            coords = pca.fit_transform(Z)
        elif Z.shape[1] == 2:
            coords = Z
        else:
            coords = np.column_stack([Z, np.zeros(len(Z))])

        points: list[VAELatentPoint] = []
        for (acc_id, tx_id), (x, y), err in zip(meta, coords, errors, strict=False):
            points.append(
                VAELatentPoint(
                    account_id=acc_id,
                    transaction_id=tx_id,
                    x=round(float(x), 4),
                    y=round(float(y), 4),
                    reconstruction_error=round(err, 4),
                    is_anomaly=err >= p95,
                )
            )

        return VAELatentSpaceResponse(points=points, threshold_p95=p95, threshold_p99=p99)

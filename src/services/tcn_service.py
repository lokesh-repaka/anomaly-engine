from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core.errors import BadRequestError
from src.core.logging import get_logger
from src.ml.sequence_builder import SEQUENCE_FEATURE_NAMES, AccountSequenceBuilder
from src.ml.tcn_detector import TCNAnomalyDetector, TCNDetector
from src.mlops.prometheus_metrics import MODEL_ACCURACY_GAUGE
from src.mlops.tracking import (
    log_mlflow_metrics,
    log_mlflow_model,
    log_mlflow_params,
    mlflow_run,
)
from src.schemas.ml_tcn import TCNModelInfo, TCNTrainingResponse

logger = get_logger(__name__)


class TCNService:
    """Service orchestrating Temporal Convolutional Network sequence model training (Tier 8)."""

    @classmethod
    def train(
        cls,
        session: Session,
        seq_len: int = 10,
        min_accounts: int = 5,
        epochs: int = 35,
        learning_rate: float = 0.002,
        dry_run: bool = False,
        model_path: str | Path | None = None,
    ) -> TCNTrainingResponse:
        settings = get_settings()

        # 1. Build sequence dataset from database
        X_seqs, y_labels, accounts_count = AccountSequenceBuilder.build_dataset_from_db(
            session=session,
            seq_len=seq_len,
            min_accounts=min_accounts,
        )

        if len(X_seqs) < 10 or accounts_count < min_accounts:
            raise BadRequestError(
                f"Insufficient historical sequences ({len(X_seqs)} sequences across "
                f"{accounts_count} accounts). Requires at least 10 sequential windows "
                f"across {min_accounts} unique accounts.",
                code="INSUFFICIENT_SEQUENCE_DATA",
            )

        # 2. PyTorch Dataset & Model
        X_tensor = torch.from_numpy(X_seqs).float()
        y_tensor = torch.from_numpy(y_labels).float().unsqueeze(1)

        torch.manual_seed(42)
        model = TCNAnomalyDetector(in_features=len(SEQUENCE_FEATURE_NAMES))
        model.train()

        pos_count = float(np.sum(y_labels == 1.0))
        neg_count = float(np.sum(y_labels == 0.0))
        pos_weight = torch.tensor([max(1.0, neg_count / max(1.0, pos_count))])

        criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
        optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate, weight_decay=1e-4)

        batch_size = min(32, len(X_tensor))
        final_loss = 0.0

        for _ in range(epochs):
            perm = torch.randperm(X_tensor.size(0))
            epoch_loss = 0.0
            for i in range(0, X_tensor.size(0), batch_size):
                idx = perm[i : i + batch_size]
                bx, by = X_tensor[idx], y_tensor[idx]

                optimizer.zero_grad()
                logits = model(bx)
                loss = criterion(logits, by)
                loss.backward()
                optimizer.step()
                epoch_loss += loss.item()

            final_loss = epoch_loss / max(1, len(X_tensor) // batch_size)

        # 3. Validation metric
        model.eval()
        with torch.no_grad():
            eval_logits = model(X_tensor)
            eval_preds = (torch.sigmoid(eval_logits) >= 0.5).float()
            accuracy = float((eval_preds == y_tensor).float().mean().item())

        model_version = f"tcn_v{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
        trained_at = datetime.now(UTC)

        # 4. Save checkpoint if not dry run
        if not dry_run:
            target_path = Path(model_path or settings.TCN_MODEL_PATH)
            target_path.parent.mkdir(parents=True, exist_ok=True)

            checkpoint = {
                "state_dict": model.state_dict(),
                "version": model_version,
                "seq_len": seq_len,
                "accounts_trained": accounts_count,
                "sequences_count": len(X_seqs),
                "metrics": {
                    "accuracy": round(accuracy, 4),
                    "loss": round(final_loss, 4),
                },
                "trained_at": trained_at,
            }
            torch.save(checkpoint, target_path)

            # Reload detector singleton
            detector = TCNDetector.get_instance()
            detector.load_model(target_path)

            logger.info(
                "tcn_model_trained_and_persisted",
                model_version=model_version,
                accounts=accounts_count,
                sequences=len(X_seqs),
                accuracy=round(accuracy, 4),
            )

        # 5. MLflow Tracking & Prometheus Gauge Logging (MLOps Phase 1)
        with mlflow_run(
            experiment_name=settings.MLFLOW_EXPERIMENT_TCN,
            run_name=f"tcn-{model_version}",
            tags={"tier": "8", "seq_len": str(seq_len), "dry_run": str(dry_run)},
        ):
            log_mlflow_params({
                "seq_len": seq_len,
                "epochs": epochs,
                "learning_rate": learning_rate,
                "accounts_count": accounts_count,
                "sequences_count": len(X_seqs),
            })
            log_mlflow_metrics({
                "final_loss": round(final_loss, 4),
                "accuracy": round(accuracy, 4),
                "accounts_count": accounts_count,
                "sequences_count": len(X_seqs),
            })
            if not dry_run:
                log_mlflow_model(model, artifact_path="tcn_model", registered_model_name="anomoly-tcn", flavor="pytorch")
                MODEL_ACCURACY_GAUGE.labels(model_name="tcn", tier="8").set(round(accuracy, 4))

        return TCNTrainingResponse(
            model_version=model_version,
            seq_len=seq_len,
            accounts_trained=accounts_count,
            sequences_count=len(X_seqs),
            final_loss=round(final_loss, 4),
            accuracy=round(accuracy, 4),
            trained_at=trained_at,
            message=(
                "Temporal Convolutional Network (TCN) trained successfully "
                "on transaction histories."
            )
            if not dry_run
            else "Dry run completed. Sequences validated without saving model.",
        )

    @staticmethod
    def get_model_status() -> TCNModelInfo:
        detector = TCNDetector.get_instance()
        return detector.get_info()

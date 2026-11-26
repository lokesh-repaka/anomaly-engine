#!/usr/bin/env python3
"""CLI script to train Tier 6 Variational Autoencoder model."""
from __future__ import annotations

import argparse
import sys

from src.database import SessionLocal
from src.core.logging import get_logger
from src.services.vae_service import VAEService

logger = get_logger("scripts.train_vae")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Tier 6 VAE Anomaly Model")
    parser.add_argument("--min-samples", type=int, default=30, help="Minimum transactions required")
    parser.add_argument("--epochs", type=int, default=60, help="Training epochs")
    parser.add_argument("--latent-dim", type=int, default=8, help="Latent bottleneck dimension")
    parser.add_argument("--lr", type=float, default=0.001, help="Learning rate")
    parser.add_argument("--dry-run", action="store_true", help="Dry run without writing model artifact")
    args = parser.parse_args()

    session = SessionLocal()
    try:
        print(f"Initiating VAE training (epochs={args.epochs}, latent_dim={args.latent_dim}, min_samples={args.min_samples})...")
        res = VAEService.train(
            session=session,
            min_samples=args.min_samples,
            epochs=args.epochs,
            latent_dim=args.latent_dim,
            learning_rate=args.lr,
            dry_run=args.dry_run,
        )
        print("Training completed successfully!")
        print(f"Model version: {res.model_version}")
        print(f"Samples count: {res.samples_count}")
        print(f"Final Loss:    {res.final_loss}")
        print(f"Thresholds:    {res.thresholds}")
    except Exception as e:
        print(f"Training failed: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        session.close()


if __name__ == "__main__":
    main()

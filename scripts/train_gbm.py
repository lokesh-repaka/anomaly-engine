#!/usr/bin/env python3
"""CLI script to train Tier 5 Gradient Boosted Trees model."""
from __future__ import annotations

import argparse
import sys

from src.database import SessionLocal
from src.core.logging import get_logger
from src.services.gbm_service import GBMService

logger = get_logger("scripts.train_gbm")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Tier 5 GBM Anomaly Model")
    parser.add_argument("--min-samples", type=int, default=10, help="Minimum feedback samples required")
    parser.add_argument("--model-type", choices=["auto", "xgboost", "lightgbm", "hist_gradient_boosting"], default="auto")
    parser.add_argument("--dry-run", action="store_true", help="Dry run without writing model artifact")
    args = parser.parse_args()

    session = SessionLocal()
    try:
        print(f"Initiating GBM model training (model_type={args.model_type}, min_samples={args.min_samples})...")
        res = GBMService.train(
            session=session,
            min_samples=args.min_samples,
            model_type=args.model_type,
            dry_run=args.dry_run,
        )
        print("Training completed successfully!")
        print(f"Model version: {res.model_version}")
        print(f"Model engine:  {res.model_type}")
        print(f"Samples:       {res.samples_count} (Confirmed: {res.confirmed_count}, Dismissed: {res.dismissed_count})")
        print(f"Metrics:       {res.metrics}")
        if res.cv_metrics:
            print(f"Cross-Val:     {res.cv_metrics}")
    except Exception as e:
        print(f"Training failed: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        session.close()


if __name__ == "__main__":
    main()

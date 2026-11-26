#!/usr/bin/env python3
"""CLI script to train Tier 8 Time-Series TCN model."""
from __future__ import annotations

import argparse
import sys

from src.database import SessionLocal
from src.core.logging import get_logger
from src.services.tcn_service import TCNService

logger = get_logger("scripts.train_tcn")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Tier 8 TCN Anomaly Model")
    parser.add_argument("--seq-len", type=int, default=10, help="Sequence length per account")
    parser.add_argument("--min-accounts", type=int, default=5, help="Minimum accounts required")
    parser.add_argument("--epochs", type=int, default=35, help="Training epochs")
    parser.add_argument("--lr", type=float, default=0.002, help="Learning rate")
    parser.add_argument("--dry-run", action="store_true", help="Dry run without writing model artifact")
    args = parser.parse_args()

    session = SessionLocal()
    try:
        print(f"Initiating TCN training (seq_len={args.seq_len}, epochs={args.epochs}, min_accounts={args.min_accounts})...")
        res = TCNService.train(
            session=session,
            seq_len=args.seq_len,
            min_accounts=args.min_accounts,
            epochs=args.epochs,
            learning_rate=args.lr,
            dry_run=args.dry_run,
        )
        print("Training completed successfully!")
        print(f"Model version:    {res.model_version}")
        print(f"Accounts trained: {res.accounts_trained}")
        print(f"Sequences count:  {res.sequences_count}")
        print(f"Accuracy:         {res.accuracy}")
        print(f"Final Loss:       {res.final_loss}")
    except Exception as e:
        print(f"Training failed: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        session.close()


if __name__ == "__main__":
    main()

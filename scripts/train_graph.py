#!/usr/bin/env python3
"""CLI script to train Tier 7 GraphSAGE Network model."""
from __future__ import annotations

import argparse
import sys

from src.database import SessionLocal
from src.core.logging import get_logger
from src.services.graph_service import GraphService

logger = get_logger("scripts.train_graph")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Tier 7 GraphSAGE Anomaly Model")
    parser.add_argument("--min-transactions", type=int, default=50, help="Minimum transactions required")
    parser.add_argument("--lookback-days", type=int, default=7, help="Lookback window in days")
    parser.add_argument("--epochs", type=int, default=30, help="Training epochs")
    parser.add_argument("--lr", type=float, default=0.01, help="Learning rate")
    parser.add_argument("--dry-run", action="store_true", help="Dry run without saving checkpoint")
    args = parser.parse_args()

    session = SessionLocal()
    try:
        print(f"Initiating GraphSAGE training (lookback={args.lookback_days}d, epochs={args.epochs}, min_tx={args.min_transactions})...")
        res = GraphService.train(
            session=session,
            min_transactions=args.min_transactions,
            lookback_days=args.lookback_days,
            epochs=args.epochs,
            learning_rate=args.lr,
            dry_run=args.dry_run,
        )
        print("Training completed successfully!")
        print(f"Model version:    {res.model_version}")
        print(f"Nodes in graph:   {res.nodes_count}")
        print(f"Edges in graph:   {res.edges_count}")
        print(f"Account coverage: {res.account_coverage}")
        print(f"Final Loss:       {res.final_loss}")
        print(f"Topology:         {res.topology.model_dump()}")
    except Exception as e:
        print(f"Training failed: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        session.close()


if __name__ == "__main__":
    main()

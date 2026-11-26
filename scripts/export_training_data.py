#!/usr/bin/env python3
"""Exports database transactions and anomaly labels into raw CSV files for DVC versioning."""
from __future__ import annotations

import csv
from pathlib import Path
import sys
from sqlalchemy import select

# Ensure project root is on PYTHONPATH
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.core.logging import get_logger, setup_logging
from src.database import get_db_session
from src.models.anomaly import Anomaly
from src.models.feedback import AnomalyFeedback
from src.models.transaction import Transaction

logger = get_logger(__name__)


def export_data(output_dir: str = "data/raw") -> None:
    setup_logging()
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    tx_file = out_path / "transactions.csv"
    fb_file = out_path / "anomaly_labels.csv"

    with get_db_session() as session:
        # Export transactions
        tx_stmt = select(Transaction).order_by(Transaction.occurred_at.asc())
        txs = session.scalars(tx_stmt).all()

        with open(tx_file, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "id",
                "tenant_id",
                "account_id",
                "transaction_ref",
                "amount",
                "currency",
                "category",
                "merchant_name",
                "occurred_at",
            ])
            for tx in txs:
                writer.writerow([
                    str(tx.id),
                    tx.tenant_id,
                    tx.account_id,
                    tx.transaction_ref,
                    float(tx.amount) if tx.amount else 0.0,
                    tx.currency,
                    tx.category,
                    tx.merchant_name or "",
                    tx.occurred_at.isoformat() if tx.occurred_at else "",
                ])

        # Export feedback labels
        fb_stmt = select(AnomalyFeedback, Anomaly).join(Anomaly, AnomalyFeedback.anomaly_id == Anomaly.id)
        records = session.execute(fb_stmt).all()

        with open(fb_file, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "feedback_id",
                "anomaly_id",
                "transaction_id",
                "decision",
                "detection_method",
                "severity",
                "created_at",
            ])
            for fb, anom in records:
                writer.writerow([
                    str(fb.id),
                    str(fb.anomaly_id),
                    str(anom.transaction_id),
                    str(fb.decision),
                    anom.detection_method,
                    anom.severity,
                    fb.created_at.isoformat() if fb.created_at else "",
                ])

        logger.info(
            "training_data_exported_successfully",
            transactions_count=len(txs),
            feedback_count=len(records),
            tx_path=str(tx_file),
            fb_path=str(fb_file),
        )


if __name__ == "__main__":
    export_data()

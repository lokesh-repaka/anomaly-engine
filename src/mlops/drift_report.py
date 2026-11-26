from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.logging import get_logger
from src.database import get_db_session
from src.models.transaction import Transaction

logger = get_logger(__name__)

try:
    import numpy as np
    if not hasattr(np, "float_"):
        np.float_ = np.float64
    if not hasattr(np, "int_"):
        np.int_ = np.int64
    from evidently.report import Report
    from evidently.metric_preset import DataDriftPreset
    from evidently.metrics import DatasetMissingValueMetric
    EVIDENTLY_AVAILABLE = True
except Exception:
    EVIDENTLY_AVAILABLE = False


def extract_features_dataframe(transactions: list[Transaction]) -> pd.DataFrame:
    """Converts a list of Transaction models into a tabular DataFrame for drift comparison."""
    rows = []
    for tx in transactions:
        rows.append({
            "amount": float(tx.amount) if tx.amount else 0.0,
            "currency": str(tx.currency or "USD"),
            "category": str(tx.category or "STANDARD"),
            "hour_of_day": tx.occurred_at.hour if tx.occurred_at else 12,
            "day_of_week": tx.occurred_at.weekday() if tx.occurred_at else 0,
        })
    return pd.DataFrame(rows)


def run_drift_analysis(
    session: Session,
    reference_days: int = 30,
    current_days: int = 7,
    output_html_path: str = "artifacts/reports/data_drift_report.html",
    output_json_path: str = "artifacts/rule_drift_report.json",
) -> dict[str, Any]:
    """Generates an Evidently Data & Feature Drift Report comparing recent vs baseline transactions."""
    now = datetime.now(UTC)
    current_cutoff = now - timedelta(days=current_days)
    ref_cutoff = now - timedelta(days=reference_days)

    # Fetch reference dataset (e.g. older 30 to 7 days)
    ref_stmt = select(Transaction).where(
        Transaction.occurred_at >= ref_cutoff,
        Transaction.occurred_at < current_cutoff,
    )
    ref_txs = list(session.scalars(ref_stmt).all())

    # Fetch current window dataset (e.g. past 7 days)
    curr_stmt = select(Transaction).where(
        Transaction.occurred_at >= current_cutoff,
    )
    curr_txs = list(session.scalars(curr_stmt).all())

    # Fallback if sparse data
    if len(ref_txs) < 10 or len(curr_txs) < 5:
        logger.info(
            "insufficient_data_for_drift_analysis",
            ref_count=len(ref_txs),
            curr_count=len(curr_txs),
        )
        summary = {
            "dataset_drift": False,
            "drift_share": 0.0,
            "number_of_drifted_columns": 0,
            "evaluated_at": now.isoformat(),
            "message": "Insufficient transactions to calculate statistical drift.",
        }
        Path(output_json_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_json_path, "w") as f:
            json.dump(summary, f, indent=2)
        return summary

    ref_df = extract_features_dataframe(ref_txs)
    curr_df = extract_features_dataframe(curr_txs)

    if not EVIDENTLY_AVAILABLE:
        logger.warning("evidently_package_not_available")
        return {"dataset_drift": False, "message": "Evidently AI package not installed"}

    report = Report(metrics=[
        DataDriftPreset(),
        DatasetMissingValueMetric(),
    ])

    report.run(reference_data=ref_df, current_data=curr_df)

    Path(output_html_path).parent.mkdir(parents=True, exist_ok=True)
    report.save_html(output_html_path)

    report_dict = report.as_dict()
    metrics_data = report_dict.get("metrics", [])
    drift_result = metrics_data[0].get("result", {}) if metrics_data else {}

    dataset_drift = bool(drift_result.get("dataset_drift", False))
    drift_share = float(drift_result.get("drift_share", 0.0))
    drifted_cols = int(drift_result.get("number_of_drifted_columns", 0))

    summary = {
        "dataset_drift": dataset_drift,
        "drift_share": drift_share,
        "number_of_drifted_columns": drifted_cols,
        "evaluated_at": now.isoformat(),
        "reference_samples": len(ref_df),
        "current_samples": len(curr_df),
        "report_html": output_html_path,
    }

    with open(output_json_path, "w") as f:
        json.dump(summary, f, indent=2)

    logger.info("drift_analysis_completed", dataset_drift=dataset_drift, drifted_cols=drifted_cols)
    return summary


if __name__ == "__main__":
    with get_db_session() as db:
        res = run_drift_analysis(db)
        print(json.dumps(res, indent=2))

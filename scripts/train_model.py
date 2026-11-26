#!/usr/bin/env python3
"""Offline Model Training Pipeline for Tier 3 Isolation Forest Anomaly Detection (FR-902).

Trains an unsupervised Isolation Forest model on historical transaction feature vectors
from the `transaction_features` table, calculates calibrated severity thresholds,
and serializes the production model bundle artifact.
"""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.config import get_settings
from src.database import SessionLocal
from src.models.features import TransactionFeatures
from src.schemas.features import FEATURE_NAMES


def generate_synthetic_features(n_samples: int = 1500, outlier_ratio: float = 0.05) -> np.ndarray:
    """Generates synthetic 10-dimensional transaction feature vectors for bootstrapping.

    Features:
    0: account_avg_amount_30d
    1: account_std_amount_30d
    2: account_txn_count_7d
    3: account_txn_count_24h
    4: amount_to_avg_ratio
    5: time_since_last_txn_hours
    6: is_new_vendor
    7: hour_of_day
    8: day_of_week
    9: amount_log
    """
    rng = np.random.default_rng(seed=42)
    n_inliers = int(n_samples * (1 - outlier_ratio))
    n_outliers = n_samples - n_inliers

    # Inliers: 75% mature accounts with history + 25% new accounts making first clean purchases
    n_new = int(n_inliers * 0.25)
    n_mature = n_inliers - n_new

    # Mature inliers
    m_avg = rng.uniform(50.0, 500.0, size=n_mature)
    m_std = m_avg * rng.uniform(0.1, 0.4, size=n_mature)
    m_c7 = rng.integers(1, 15, size=n_mature)
    m_c24 = rng.integers(0, 4, size=n_mature)
    m_rat = rng.normal(1.0, 0.3, size=n_mature).clip(0.2, 2.5)
    m_time = rng.exponential(24.0, size=n_mature).clip(0.5, 300.0)
    m_nv = rng.binomial(1, 0.1, size=n_mature)
    m_hr = rng.integers(8, 22, size=n_mature)
    m_day = rng.integers(0, 7, size=n_mature)
    m_amt = (m_avg * m_rat).clip(5.0, 3000.0)
    m_log = np.log1p(m_amt)
    mature = np.column_stack([m_avg, m_std, m_c7, m_c24, m_rat, m_time, m_nv, m_hr, m_day, m_log])

    # New account inliers (first transaction: avg=0, time_since=720, is_new_vendor=1)
    n_avg = np.zeros(n_new)
    n_std = np.zeros(n_new)
    n_c7 = np.zeros(n_new)
    n_c24 = np.zeros(n_new)
    n_rat = np.ones(n_new)
    n_time = np.full(n_new, 720.0)
    n_nv = np.ones(n_new)
    n_hr = rng.integers(8, 22, size=n_new)
    n_day = rng.integers(0, 7, size=n_new)
    n_amt = rng.uniform(20.0, 400.0, size=n_new)
    n_log = np.log1p(n_amt)
    new_accs = np.column_stack([n_avg, n_std, n_c7, n_c24, n_rat, n_time, n_nv, n_hr, n_day, n_log])

    inliers = np.vstack([mature, new_accs])

    # Outliers: extreme spending spikes, rapid bursts, odd hours, brand new vendors
    o_avg_amt = rng.uniform(50.0, 300.0, size=n_outliers)
    o_std_amt = o_avg_amt * 0.2
    o_count_7d = rng.integers(25, 80, size=n_outliers)
    o_count_24h = rng.integers(10, 30, size=n_outliers)
    o_ratio = rng.uniform(8.0, 30.0, size=n_outliers)
    o_time_since = rng.uniform(0.01, 0.2, size=n_outliers)
    o_new_vendor = np.ones(n_outliers, dtype=int)
    o_hour = rng.choice([2, 3, 4, 23], size=n_outliers)
    o_day = rng.integers(0, 7, size=n_outliers)
    o_amt = o_avg_amt * o_ratio
    o_amt_log = np.log1p(o_amt)

    outliers = np.column_stack(
        [
            o_avg_amt,
            o_std_amt,
            o_count_7d,
            o_count_24h,
            o_ratio,
            o_time_since,
            o_new_vendor,
            o_hour,
            o_day,
            o_amt_log,
        ]
    )

    return np.vstack([inliers, outliers])


def load_dataset_from_db(session: Session | None = None) -> np.ndarray:
    """Queries persistent transaction_features table to build training matrix."""
    stmt = select(
        TransactionFeatures.account_avg_amount_30d,
        TransactionFeatures.account_std_amount_30d,
        TransactionFeatures.account_txn_count_7d,
        TransactionFeatures.account_txn_count_24h,
        TransactionFeatures.amount_to_avg_ratio,
        TransactionFeatures.time_since_last_txn_hours,
        TransactionFeatures.is_new_vendor,
        TransactionFeatures.hour_of_day,
        TransactionFeatures.day_of_week,
        TransactionFeatures.amount_log,
    )
    if session is not None:
        rows = list(session.execute(stmt).all())
        if not rows:
            return np.empty((0, len(FEATURE_NAMES)), dtype=np.float64)
        return np.array(rows, dtype=np.float64)

    with SessionLocal() as db:
        rows = list(db.execute(stmt).all())
        if not rows:
            return np.empty((0, len(FEATURE_NAMES)), dtype=np.float64)
        return np.array(rows, dtype=np.float64)


def train_and_serialize(
    output_path: Path,
    session: Session | None = None,
    contamination: float = 0.05,
    n_estimators: int = 100,
    min_samples: int = 1000,
    bootstrap: bool = True,
    version: str = "v1.0.0",
    features_data: np.ndarray | None = None,
) -> Path:
    """Executes model training, calibrates score percentiles, and serializes artifact."""
    print("=" * 70)
    print("      TIER 3 MACHINE LEARNING MODEL TRAINING (ISOLATION FOREST)      ")
    print("=" * 70)

    # 1. Gather data
    if features_data is not None:
        X = features_data
    else:
        X = load_dataset_from_db(session=session)
    print(f"Loaded {len(X)} real transaction feature vectors from database.")

    if len(X) < min_samples:
        if bootstrap:
            print(
                f"Records in DB ({len(X)}) < threshold ({min_samples}). "
                f"Bootstrapping with 1,500 synthetic transactions..."
            )
            synth_X = generate_synthetic_features(n_samples=1500, outlier_ratio=contamination)
            X = np.vstack([X, synth_X]) if len(X) > 0 else synth_X
        else:
            raise ValueError(
                f"Insufficient historical data: {len(X)} rows found (min {min_samples} required)."
            )

    print(f"Training dataset shape: {X.shape}")

    # 2. Fit Isolation Forest
    start_time = datetime.now(UTC)
    model = IsolationForest(
        n_estimators=n_estimators,
        contamination=contamination,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X)

    # 3. Compute score distributions on training set
    scores = model.decision_function(X)
    outliers_detected = int(np.sum(scores < 0.0))
    p01 = float(np.percentile(scores, 1.0))
    p05 = float(np.percentile(scores, 5.0))
    p10 = float(np.percentile(scores, 10.0))
    mean_score = float(np.mean(scores))

    # Calibrate severity thresholds based on score distribution
    critical_th = round(min(p01, -0.20), 4)
    high_th = round(min(p05, -0.10), 4)
    medium_th = 0.0

    print("\n--- Training Evaluation Metrics ---")
    print(f"Samples Evaluated: {len(X)}")
    print(f"Mean Anomaly Score: {mean_score:.4f}")
    print(
        f"Training Outliers Flagged: {outliers_detected} "
        f"({(outliers_detected / len(X)) * 100:.1f}%)"
    )
    print(f"Percentiles: 1%={p01:.4f}, 5%={p05:.4f}, 10%={p10:.4f}")
    print(f"Calibrated Thresholds -> Critical: {critical_th}, High: {high_th}, Medium: {medium_th}")

    # 4. Serialize production model bundle
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        "model": model,
        "version": version,
        "algorithm": "IsolationForest",
        "features": list(FEATURE_NAMES),
        "thresholds": {
            "critical": critical_th,
            "high": high_th,
            "medium": medium_th,
        },
        "trained_at": start_time.isoformat(),
        "n_samples": len(X),
        "contamination": contamination,
        "metrics": {
            "mean_score": mean_score,
            "p01": p01,
            "p05": p05,
            "p10": p10,
            "outlier_count": outliers_detected,
        },
    }

    joblib.dump(bundle, output_path)
    print(f"\nModel artifact successfully saved to: {output_path}")
    print("=" * 70)
    return output_path


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Train Tier 3 Isolation Forest detector.")
    parser.add_argument(
        "--output",
        type=str,
        default=settings.ML_MODEL_PATH,
        help="Target output artifact path.",
    )
    parser.add_argument(
        "--contamination",
        type=float,
        default=settings.ML_CONTAMINATION,
        help="Contamination rate.",
    )
    parser.add_argument(
        "--n-estimators",
        type=int,
        default=100,
        help="Number of isolation trees.",
    )
    parser.add_argument(
        "--min-samples",
        type=int,
        default=1000,
        help="Minimum required samples.",
    )
    parser.add_argument(
        "--bootstrap",
        action="store_true",
        default=True,
        help="Bootstrap with synthetic transactions if database has fewer than min-samples.",
    )
    parser.add_argument(
        "--version",
        type=str,
        default="v1.0.0",
        help="Semantic model version identifier.",
    )

    args = parser.parse_args()
    raw_output = Path(args.output)
    target_path = raw_output if raw_output.is_absolute() else Path(PROJECT_ROOT / raw_output)
    train_and_serialize(
        output_path=target_path,
        contamination=args.contamination,
        n_estimators=args.n_estimators,
        min_samples=args.min_samples,
        bootstrap=args.bootstrap,
        version=args.version,
    )


if __name__ == "__main__":
    main()

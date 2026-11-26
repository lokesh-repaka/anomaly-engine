"""Feast data sources for offline batch training and feature generation."""
from __future__ import annotations

from pathlib import Path

# Data paths for file-based offline feature sources
DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
RAW_DATA_PATH = DATA_DIR / "raw" / "transactions.csv"
PROCESSED_FEATURES_PATH = DATA_DIR / "processed" / "features_v1.parquet"

# Offline data source definitions (compatible with Feast FileSource / PostgreSQL Source)
OFFLINE_FEATURE_CONFIG = {
    "file_path": str(PROCESSED_FEATURES_PATH),
    "timestamp_field": "occurred_at",
    "created_timestamp_column": "created_at",
}

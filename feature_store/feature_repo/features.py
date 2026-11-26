"""Feast Feature Views and Entity definitions for the ANOMOLY platform.

This mirrors the 10-dimensional feature extraction vector in src/ml/features.py:
1. account_avg_amount_30d
2. account_std_amount_30d
3. account_txn_count_7d
4. account_txn_count_24h
5. amount_to_avg_ratio
6. time_since_last_txn_hours
7. is_new_vendor
8. hour_of_day
9. day_of_week
10. amount_log
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

# Schema definitions
FEATURE_FIELDS: list[dict[str, str]] = [
    {"name": "account_avg_amount_30d", "dtype": "Float64", "description": "30-day historical mean amount"},
    {"name": "account_std_amount_30d", "dtype": "Float64", "description": "30-day standard deviation of amount"},
    {"name": "account_txn_count_7d", "dtype": "Int64", "description": "Transaction velocity in trailing 7 days"},
    {"name": "account_txn_count_24h", "dtype": "Int64", "description": "Transaction velocity in trailing 24 hours"},
    {"name": "amount_to_avg_ratio", "dtype": "Float64", "description": "Ratio of amount to historical average"},
    {"name": "time_since_last_txn_hours", "dtype": "Float64", "description": "Elapsed hours since last outbound transfer"},
    {"name": "is_new_vendor", "dtype": "Int64", "description": "Flag indicating first interaction with vendor/recipient"},
    {"name": "hour_of_day", "dtype": "Int64", "description": "Hour of day (0-23) in UTC"},
    {"name": "day_of_week", "dtype": "Int64", "description": "Day of week (0-6) where 0=Monday"},
    {"name": "amount_log", "dtype": "Float64", "description": "Natural logarithm of the transaction amount"},
]

ENTITY_NAME = "account_id"
ENTITY_DESCRIPTION = "Unique banking account identifier"
FEATURE_VIEW_NAME = "transaction_behavioral_features"
FEATURE_TTL_DAYS = 7


def get_feature_view_schema() -> dict[str, Any]:
    """Returns canonical metadata for the behavioral feature view."""
    return {
        "view_name": FEATURE_VIEW_NAME,
        "entity": ENTITY_NAME,
        "ttl": str(timedelta(days=FEATURE_TTL_DAYS)),
        "features": FEATURE_FIELDS,
        "feature_count": len(FEATURE_FIELDS),
    }

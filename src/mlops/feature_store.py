"""Feast and Unified Feature Store access layer for ANOMOLY platform.

Ensures zero training-serving skew by serving the identical 10-dimensional feature
vector across both offline training pipelines and online real-time inference.
"""
from __future__ import annotations

import json
from typing import Any
from sqlalchemy.orm import Session

from src.core.logging import get_logger
from src.ml.features import FeatureExtractor
from src.models.transaction import Transaction

logger = get_logger(__name__)

FEATURE_STORE_PREFIX = "fs:account:"


def get_redis_client() -> Any | None:
    """Safe helper to obtain connected Redis client with short timeout."""
    try:
        import redis
        from src.config import get_settings
        settings = get_settings()
        client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True, socket_timeout=0.5)
        client.ping()
        return client
    except Exception:
        return None


class UnifiedFeatureStore:
    """Hybrid feature store providing Feast-compatible online and offline feature access."""

    @staticmethod
    def get_online_features(account_id: str, session: Session | None = None) -> dict[str, Any] | None:
        """Retrieves low-latency behavioral features for an account from the online store (Redis).

        Falls back to PostgreSQL feature repository if Redis key is missing.
        """
        redis_client = get_redis_client()
        key = f"{FEATURE_STORE_PREFIX}{account_id}"

        # 1. Try online store (Redis)
        if redis_client is not None:
            try:
                cached = redis_client.get(key)
                if cached:
                    return json.loads(cached)
            except Exception as e:
                logger.warning("online_feature_store_read_error", account_id=account_id, error=str(e))

        # 2. Try offline store (Postgres)
        if session is not None:
            try:
                from src.models.features import TransactionFeatures
                from src.models.transaction import Transaction

                latest_feat = (
                    session.query(TransactionFeatures)
                    .join(Transaction, TransactionFeatures.transaction_id == Transaction.id)
                    .filter(Transaction.account_id == account_id)
                    .order_by(TransactionFeatures.created_at.desc())
                    .first()
                )
                if latest_feat:
                    features_dict = {
                        "account_avg_amount_30d": latest_feat.account_avg_amount_30d,
                        "account_std_amount_30d": latest_feat.account_std_amount_30d,
                        "account_txn_count_7d": latest_feat.account_txn_count_7d,
                        "account_txn_count_24h": latest_feat.account_txn_count_24h,
                        "amount_to_avg_ratio": latest_feat.amount_to_avg_ratio,
                        "time_since_last_txn_hours": latest_feat.time_since_last_txn_hours,
                        "is_new_vendor": latest_feat.is_new_vendor,
                        "hour_of_day": latest_feat.hour_of_day,
                        "day_of_week": latest_feat.day_of_week,
                        "amount_log": latest_feat.amount_log,
                    }
                    # Populate online store for future lookups
                    if redis_client is not None:
                        try:
                            redis_client.setex(key, 86400, json.dumps(features_dict))
                        except Exception:
                            pass
                    return features_dict
            except Exception as e:
                logger.warning("offline_feature_store_read_error", account_id=account_id, error=str(e))

        return None

    @staticmethod
    def materialize_online_features(
        account_id: str,
        features: dict[str, Any],
        ttl_seconds: int = 86400 * 7,
    ) -> bool:
        """Writes / materializes updated behavioral features into the Redis online store."""
        redis_client = get_redis_client()
        if redis_client is None:
            return False

        key = f"{FEATURE_STORE_PREFIX}{account_id}"
        try:
            redis_client.setex(key, ttl_seconds, json.dumps(features))
            return True
        except Exception as e:
            logger.warning("online_feature_materialize_error", account_id=account_id, error=str(e))
            return False

    @staticmethod
    def get_feature_catalog() -> dict[str, Any]:
        """Returns the registered Feast feature catalog and view schema."""
        from feature_store.feature_repo.features import get_feature_view_schema
        return get_feature_view_schema()

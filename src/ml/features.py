from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select

from src.models.features import TransactionFeatures
from src.models.transaction import Transaction
from src.schemas.features import TransactionFeatureVector

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


def _to_utc(dt: datetime) -> datetime:
    """Ensures datetime is timezone-aware UTC for cross-database consistency."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class FeatureExtractor:
    """Computes and persists derived 10-dimensional feature vectors per transaction (FR-901).

    Optimized with a single indexed SQL lookback query over the 30-day window,
    computing all behavioral, temporal, and velocity statistics in memory in < 2ms.
    """

    @classmethod
    def extract(cls, transaction: Transaction, session: Session) -> TransactionFeatureVector:
        """Extracts the 10-feature vector for an incoming transaction."""
        t = _to_utc(transaction.occurred_at)
        current_amount = float(transaction.amount)
        window_start = t - timedelta(days=30)

        # Single indexed query on ix_transactions_account_occurred (account_id, occurred_at DESC)
        stmt = select(
            Transaction.amount,
            Transaction.merchant_name,
            Transaction.occurred_at,
        ).where(
            Transaction.account_id == transaction.account_id,
            Transaction.occurred_at >= window_start,
            Transaction.occurred_at <= t,
        )

        if hasattr(transaction, "tenant_id") and transaction.tenant_id:
            stmt = stmt.where(Transaction.tenant_id == transaction.tenant_id)

        if transaction.transaction_ref:
            stmt = stmt.where(Transaction.transaction_ref != transaction.transaction_ref)
        if transaction.id is not None:
            stmt = stmt.where(Transaction.id != transaction.id)

        stmt = stmt.order_by(Transaction.occurred_at.desc())
        rows = list(session.execute(stmt).all())

        hour_of_day = t.hour
        day_of_week = t.weekday()
        amount_log = round(math.log1p(current_amount), 4)

        if not rows:
            return TransactionFeatureVector(
                account_avg_amount_30d=0.0,
                account_std_amount_30d=0.0,
                account_txn_count_7d=0,
                account_txn_count_24h=0,
                amount_to_avg_ratio=1.0,
                time_since_last_txn_hours=720.0,
                is_new_vendor=1 if transaction.merchant_name else 0,
                hour_of_day=hour_of_day,
                day_of_week=day_of_week,
                amount_log=amount_log,
            )

        amounts = [float(r[0]) for r in rows]
        vendors = {str(r[1]).strip().lower() for r in rows if r[1]}
        dates = [_to_utc(r[2]) for r in rows]

        count_30d = len(amounts)
        avg_30d = sum(amounts) / count_30d

        if count_30d >= 2:
            variance = sum((x - avg_30d) ** 2 for x in amounts) / (count_30d - 1)
            std_30d = math.sqrt(variance)
        else:
            std_30d = 0.0

        t_7d = t - timedelta(days=7)
        t_24h = t - timedelta(hours=24)

        count_7d = sum(1 for d in dates if d >= t_7d)
        count_24h = sum(1 for d in dates if d >= t_24h)

        ratio = round(current_amount / avg_30d, 4) if avg_30d > 0 else 1.0

        # Most recent prior transaction is first item due to DESC sort
        last_occurred = dates[0]
        time_since_last = max(0.0, (t - last_occurred).total_seconds() / 3600.0)

        if transaction.merchant_name and transaction.merchant_name.strip():
            merchant_clean = transaction.merchant_name.strip().lower()
            is_new = 0 if merchant_clean in vendors else 1
        else:
            is_new = 0

        return TransactionFeatureVector(
            account_avg_amount_30d=round(avg_30d, 2),
            account_std_amount_30d=round(std_30d, 2),
            account_txn_count_7d=count_7d,
            account_txn_count_24h=count_24h,
            amount_to_avg_ratio=ratio,
            time_since_last_txn_hours=round(time_since_last, 2),
            is_new_vendor=is_new,
            hour_of_day=hour_of_day,
            day_of_week=day_of_week,
            amount_log=amount_log,
        )

    @classmethod
    def persist_features(
        cls,
        transaction: Transaction,
        features: TransactionFeatureVector,
        session: Session,
    ) -> TransactionFeatures:
        """Persists the computed feature vector to the transaction_features table."""
        tx_id = transaction.id or uuid.uuid4()
        transaction.id = tx_id
        record = TransactionFeatures(
            transaction_id=tx_id,
            account_avg_amount_30d=features.account_avg_amount_30d,
            account_std_amount_30d=features.account_std_amount_30d,
            account_txn_count_7d=features.account_txn_count_7d,
            account_txn_count_24h=features.account_txn_count_24h,
            amount_to_avg_ratio=features.amount_to_avg_ratio,
            time_since_last_txn_hours=features.time_since_last_txn_hours,
            is_new_vendor=features.is_new_vendor,
            hour_of_day=features.hour_of_day,
            day_of_week=features.day_of_week,
            amount_log=features.amount_log,
        )
        record.transaction = transaction
        transaction.features = record
        session.add(record)
        return record

    @classmethod
    def extract_batch(
        cls,
        transactions: list[Transaction],
        session: Session,
    ) -> list[TransactionFeatureVector]:
        """Extracts feature vectors for a list of transactions."""
        return [cls.extract(tx, session) for tx in transactions]

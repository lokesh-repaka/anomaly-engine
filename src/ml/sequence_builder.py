from __future__ import annotations

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.transaction import Transaction

SEQUENCE_FEATURE_NAMES = [
    "amount_log",
    "hour_of_day",
    "day_of_week",
    "time_delta_hours_log",
    "is_large_amount",
]


class AccountSequenceBuilder:
    """Constructs rolling historical feature sequences for sequential anomaly detection."""

    @staticmethod
    def extract_step_features(tx: Transaction, prev_tx: Transaction | None = None) -> list[float]:
        amt = float(tx.amount)
        amount_log = float(np.log1p(amt))

        if tx.occurred_at:
            hour = tx.occurred_at.hour / 24.0
            dow = tx.occurred_at.weekday() / 7.0
        else:
            hour = 0.5
            dow = 0.5

        if prev_tx and prev_tx.occurred_at and tx.occurred_at:
            diff_sec = max(0.0, (tx.occurred_at - prev_tx.occurred_at).total_seconds())
            delta_hours = diff_sec / 3600.0
            time_delta_log = float(np.log1p(delta_hours))
        else:
            time_delta_log = 0.0

        is_large = 1.0 if amt >= 5000.0 else 0.0

        return [amount_log, hour, dow, time_delta_log, is_large]

    @classmethod
    def build_sequence_for_transaction(
        cls,
        transaction: Transaction,
        session: Session,
        seq_len: int = 10,
    ) -> np.ndarray:
        """Returns sequence of shape (seq_len, num_features) ending with current transaction."""
        stmt = (
            select(Transaction)
            .where(
                Transaction.account_id == transaction.account_id,
                Transaction.occurred_at <= transaction.occurred_at,
            )
            .order_by(Transaction.occurred_at.desc())
            .limit(seq_len)
        )
        history = list(session.scalars(stmt).all())
        history.reverse()  # Chronological order

        steps: list[list[float]] = []
        for i, tx in enumerate(history):
            prev = history[i - 1] if i > 0 else None
            steps.append(cls.extract_step_features(tx, prev))

        feat_dim = len(SEQUENCE_FEATURE_NAMES)
        arr = np.zeros((seq_len, feat_dim), dtype=np.float32)

        if steps:
            # Place at the end of the padded sequence
            actual_len = min(seq_len, len(steps))
            arr[-actual_len:] = np.asarray(steps[-actual_len:], dtype=np.float32)

        return arr

    @classmethod
    def build_dataset_from_db(
        cls,
        session: Session,
        seq_len: int = 10,
        min_accounts: int = 5,
    ) -> tuple[np.ndarray, np.ndarray, int]:
        """Extracts rolling sequences across all accounts for model training."""
        stmt = select(Transaction).order_by(Transaction.account_id, Transaction.occurred_at.asc())
        all_txs = session.scalars(stmt).all()

        by_account: dict[str, list[Transaction]] = {}
        for tx in all_txs:
            by_account.setdefault(str(tx.account_id), []).append(tx)

        X_sequences: list[np.ndarray] = []
        y_labels: list[float] = []

        valid_accounts = 0
        for _acc_id, tx_list in by_account.items():
            if len(tx_list) < 2:
                continue
            valid_accounts += 1

            for i in range(1, len(tx_list)):
                window = tx_list[max(0, i - seq_len + 1) : i + 1]
                steps = []
                for j, tx in enumerate(window):
                    prev = window[j - 1] if j > 0 else None
                    steps.append(cls.extract_step_features(tx, prev))

                feat_dim = len(SEQUENCE_FEATURE_NAMES)
                seq_arr = np.zeros((seq_len, feat_dim), dtype=np.float32)
                actual_len = min(seq_len, len(steps))
                seq_arr[-actual_len:] = np.asarray(steps[-actual_len:], dtype=np.float32)

                # Heuristic sequence label: high velocity (rapid transactions) or extreme amount step
                curr_tx = window[-1]
                prev_tx = window[-2]
                time_diff = (
                    (curr_tx.occurred_at - prev_tx.occurred_at).total_seconds()
                    if (curr_tx.occurred_at and prev_tx.occurred_at)
                    else 999999
                )
                is_velocity_burst = time_diff < 120 and float(curr_tx.amount) > 1000
                is_spike = float(curr_tx.amount) > 8000

                label = 1.0 if (is_velocity_burst or is_spike) else 0.0

                X_sequences.append(seq_arr)
                y_labels.append(label)

        if not X_sequences:
            return (
                np.empty((0, seq_len, len(SEQUENCE_FEATURE_NAMES)), dtype=np.float32),
                np.empty(0, dtype=np.float32),
                0,
            )

        return (
            np.array(X_sequences, dtype=np.float32),
            np.array(y_labels, dtype=np.float32),
            valid_accounts,
        )

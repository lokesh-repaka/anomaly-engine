from __future__ import annotations

import math
from datetime import timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select

from src.core.constants import DetectionMethod
from src.models.transaction import Transaction
from src.rules.base import BaseRule, RuleEvaluationResult

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


class ZScoreRule(BaseRule):
    """Tier 2 Statistical Anomaly Detection Rule using rolling Z-Score.

    Evaluates whether an incoming transaction's monetary amount is a statistical
    outlier (|z| > threshold) compared to the account's historical spending
    distribution (mean μ, standard deviation σ) over a lookback window.
    """

    def evaluate(self, transaction: Transaction, session: Session) -> RuleEvaluationResult | None:
        threshold = float(self.parameters.get("threshold", 3.0))
        min_samples = int(self.parameters.get("min_samples", 5))
        window_days = self.parameters.get("window_days", 30)
        category_specific = bool(self.parameters.get("category_specific", False))

        # Query historical transaction amounts for this account
        stmt = select(Transaction.amount).where(
            Transaction.account_id == transaction.account_id,
        )

        if hasattr(transaction, "tenant_id") and transaction.tenant_id:
            stmt = stmt.where(Transaction.tenant_id == transaction.tenant_id)

        # Apply sliding lookback window if configured
        if window_days is not None:
            window_start = transaction.occurred_at - timedelta(days=int(window_days))
            stmt = stmt.where(
                Transaction.occurred_at >= window_start,
                Transaction.occurred_at <= transaction.occurred_at,
            )
        else:
            stmt = stmt.where(Transaction.occurred_at <= transaction.occurred_at)

        # Apply optional category filter
        if category_specific and transaction.category:
            stmt = stmt.where(Transaction.category == transaction.category)

        # Exclude current transaction from historical baseline to prevent self-contamination
        if transaction.transaction_ref:
            stmt = stmt.where(Transaction.transaction_ref != transaction.transaction_ref)
        if transaction.id is not None:
            stmt = stmt.where(Transaction.id != transaction.id)

        raw_amounts = list(session.scalars(stmt).all())
        sample_count = len(raw_amounts)

        # Guard against false positives on sparse history
        if sample_count < min_samples:
            return None

        # Convert Decimal values to float for statistical computation
        amounts = [float(a) for a in raw_amounts]
        current_amount = float(transaction.amount)

        # Sample mean (μ)
        mean = sum(amounts) / sample_count

        # Sample standard deviation (σ) using Bessel's correction (N - 1)
        variance = sum((x - mean) ** 2 for x in amounts) / (sample_count - 1)
        std_dev = math.sqrt(variance)

        # Handle zero or near-zero variance (all historical transactions identical)
        if std_dev < 1e-6:
            if abs(current_amount - mean) < 1e-4:
                z_score = 0.0
            else:
                # Any deviation from zero variance is an extreme outlier
                z_score = 999.0
        else:
            z_score = (current_amount - mean) / std_dev

        # Flag violation if absolute z-score strictly exceeds threshold
        if abs(z_score) > threshold:
            details = {
                "rule_type": self.rule_type,
                "z_score": round(z_score, 2),
                "threshold": threshold,
                "rolling_mean": round(mean, 2),
                "rolling_std": round(std_dev, 2),
                "sample_count": sample_count,
                "actual_amount": current_amount,
                "window_days": window_days,
                "category_specific": category_specific,
            }
            if category_specific:
                details["category"] = transaction.category

            direction = "higher" if z_score > 0 else "lower"
            description = (
                f"Transaction amount ${current_amount:.2f} is {abs(z_score):.1f} std deviations "
                f"{direction} than historical mean (${mean:.2f} ± ${std_dev:.2f}, n={sample_count})"
            )
            details["description"] = description

            return RuleEvaluationResult(
                rule_id=self.rule_id,
                rule_name=self.name,
                rule_type=self.rule_type,
                severity=self.severity,
                account_id=transaction.account_id,
                details=details,
                detection_method=DetectionMethod.STATISTICAL.value,
            )

        return None

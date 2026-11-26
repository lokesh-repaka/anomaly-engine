from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from sqlalchemy import func, select

from src.models.transaction import Transaction
from src.rules.base import BaseRule, RuleEvaluationResult

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


class FrequencyRule(BaseRule):
    """Detects abnormal transaction bursts or velocity spikes for an account
    within a sliding window.
    """

    def evaluate(self, transaction: Transaction, session: Session) -> RuleEvaluationResult | None:
        window_minutes = int(self.parameters.get("window_minutes", 1))
        max_count = int(self.parameters.get("max_count", 5))

        window_start = transaction.occurred_at - timedelta(minutes=window_minutes)
        window_end = transaction.occurred_at

        # Count prior transactions for this account in the window
        stmt = select(func.count(Transaction.id)).where(
            Transaction.account_id == transaction.account_id,
            Transaction.occurred_at >= window_start,
            Transaction.occurred_at <= window_end,
        )

        if hasattr(transaction, "tenant_id") and transaction.tenant_id:
            stmt = stmt.where(Transaction.tenant_id == transaction.tenant_id)

        # Exclude current transaction if already staged/persisted
        if transaction.transaction_ref:
            stmt = stmt.where(Transaction.transaction_ref != transaction.transaction_ref)
        if transaction.id is not None:
            stmt = stmt.where(Transaction.id != transaction.id)

        prior_count = session.scalar(stmt) or 0
        total_count = prior_count + 1

        # Triggers when incoming transaction pushes total beyond max_count
        if total_count > max_count:
            details = {
                "rule_type": self.rule_type,
                "window_minutes": window_minutes,
                "max_count": max_count,
                "actual_count": total_count,
            }
            return RuleEvaluationResult(
                rule_id=self.rule_id,
                rule_name=self.name,
                rule_type=self.rule_type,
                severity=self.severity,
                account_id=transaction.account_id,
                details=details,
            )

        return None

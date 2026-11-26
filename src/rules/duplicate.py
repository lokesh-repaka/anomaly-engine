from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select

from src.models.transaction import Transaction
from src.rules.base import BaseRule, RuleEvaluationResult

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


class DuplicateRule(BaseRule):
    """Detects rapid identical transactions for an account within a sliding time window."""

    def evaluate(self, transaction: Transaction, session: Session) -> RuleEvaluationResult | None:
        window_minutes = int(self.parameters.get("window_minutes", 10))
        match_fields = self.parameters.get(
            "match_fields",
            ["account_id", "amount", "category"],
        )

        window_start = transaction.occurred_at - timedelta(minutes=window_minutes)
        window_end = transaction.occurred_at

        # Build duplicate lookup query
        stmt = select(Transaction).where(
            Transaction.account_id == transaction.account_id,
            Transaction.occurred_at >= window_start,
            Transaction.occurred_at <= window_end,
        )

        if hasattr(transaction, "tenant_id") and transaction.tenant_id:
            stmt = stmt.where(Transaction.tenant_id == transaction.tenant_id)

        if "amount" in match_fields:
            stmt = stmt.where(Transaction.amount == transaction.amount)

        if "category" in match_fields:
            stmt = stmt.where(Transaction.category == transaction.category)

        if "merchant_name" in match_fields and transaction.merchant_name is not None:
            stmt = stmt.where(Transaction.merchant_name == transaction.merchant_name)

        # Exclude current transaction itself
        if transaction.transaction_ref:
            stmt = stmt.where(Transaction.transaction_ref != transaction.transaction_ref)
        if transaction.id is not None:
            stmt = stmt.where(Transaction.id != transaction.id)

        # Order by latest match first
        matched = session.scalars(stmt.order_by(Transaction.occurred_at.desc()).limit(1)).first()

        if matched is not None:
            details = {
                "rule_type": self.rule_type,
                "window_minutes": window_minutes,
                "match_fields": match_fields,
                "matched_transaction_ref": matched.transaction_ref,
                "matched_transaction_id": str(matched.id),
                "matched_occurred_at": matched.occurred_at.isoformat(),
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

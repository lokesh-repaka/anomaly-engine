from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from src.rules.base import BaseRule, RuleEvaluationResult

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from src.models.transaction import Transaction


class ThresholdRule(BaseRule):
    """Evaluates whether a transaction amount exceeds a configured monetary limit.

    Supports optional spending category scoping.
    """

    def evaluate(self, transaction: Transaction, session: Session) -> RuleEvaluationResult | None:
        raw_max = self.parameters.get("max_amount")
        if raw_max is None:
            return None

        max_amount = Decimal(str(raw_max))
        tx_amount = Decimal(str(transaction.amount))

        # Check optional category filter (case-insensitive)
        rule_category = self.parameters.get("category")
        if rule_category and rule_category.strip():
            if transaction.category.strip().upper() != rule_category.strip().upper():
                return None

        # Violation check: amount strictly greater than threshold
        if tx_amount > max_amount:
            delta = tx_amount - max_amount
            details = {
                "rule_type": self.rule_type,
                "threshold": float(max_amount),
                "actual_amount": float(tx_amount),
                "difference": float(delta),
            }
            if rule_category:
                details["category"] = rule_category

            return RuleEvaluationResult(
                rule_id=self.rule_id,
                rule_name=self.name,
                rule_type=self.rule_type,
                severity=self.severity,
                account_id=transaction.account_id,
                details=details,
            )

        return None

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import selectinload

from src.core.constants import ClauseType, DetectionMethod, RuleType, Severity
from src.core.logging import get_logger
from src.models.contract import Contract
from src.rules.base import BaseRule, RuleEvaluationResult

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from src.models.transaction import Transaction

logger = get_logger(__name__)


def evaluate_contracts_for_transaction(
    transaction: Transaction,
    session: Session,
    contracts: list[Contract] | None = None,
) -> list[RuleEvaluationResult]:
    """Evaluates an incoming transaction against contractual agreements (FR-402).

    Matches contracts based on vendor_id (from merchant_name or metadata) and account_id,
    verifying date validity (effective_from <= occurred_at <= effective_to).
    """
    vendor_id = transaction.merchant_name or transaction.metadata_dict.get("vendor_id")
    if not vendor_id:
        return []

    # Normalizing timezone for comparison
    tx_time = transaction.occurred_at

    if contracts is not None:
        active_contracts = [
            c
            for c in contracts
            if (
                not hasattr(transaction, "tenant_id")
                or not transaction.tenant_id
                or getattr(c, "tenant_id", None) == transaction.tenant_id
            )
            and c.vendor_id == str(vendor_id)
            and (c.account_id is None or c.account_id == transaction.account_id)
            and c.effective_from <= tx_time <= c.effective_to
        ]
    else:
        account_filter = or_(
            Contract.account_id == transaction.account_id,
            Contract.account_id.is_(None),
        )

        conditions = [
            Contract.vendor_id == str(vendor_id),
            account_filter,
            Contract.is_active.is_(True),
            Contract.effective_from <= tx_time,
            Contract.effective_to >= tx_time,
        ]
        if hasattr(transaction, "tenant_id") and transaction.tenant_id:
            conditions.append(Contract.tenant_id == transaction.tenant_id)

        stmt = select(Contract).where(and_(*conditions)).options(selectinload(Contract.clauses))

        active_contracts = list(session.execute(stmt).scalars().all())

    results: list[RuleEvaluationResult] = []

    for contract in active_contracts:
        for clause in contract.clauses:
            clause_type = clause.clause_type.upper()
            violation_details: dict[str, Any] | None = None

            if clause_type == ClauseType.MAX_AMOUNT.value:
                tx_amount = Decimal(str(transaction.amount))
                if tx_amount > clause.parameter_value:
                    violation_details = {
                        "violation": "MAX_AMOUNT_EXCEEDED",
                        "contract_id": str(contract.id),
                        "contract_name": contract.name,
                        "clause_id": str(clause.id),
                        "clause_type": clause.clause_type,
                        "parameter_name": clause.parameter_name,
                        "expected_limit": float(clause.parameter_value),
                        "actual_amount": float(tx_amount),
                        "excess_amount": float(tx_amount - clause.parameter_value),
                    }

            elif clause_type == ClauseType.MAX_UNIT_PRICE.value:
                unit_price = transaction.metadata_dict.get("unit_price")
                if unit_price is not None:
                    parsed_price = Decimal(str(unit_price))
                    if parsed_price > clause.parameter_value:
                        violation_details = {
                            "violation": "MAX_UNIT_PRICE_EXCEEDED",
                            "contract_id": str(contract.id),
                            "contract_name": contract.name,
                            "clause_id": str(clause.id),
                            "clause_type": clause.clause_type,
                            "parameter_name": clause.parameter_name,
                            "expected_max_unit_price": float(clause.parameter_value),
                            "actual_unit_price": float(parsed_price),
                            "excess_unit_price": float(parsed_price - clause.parameter_value),
                        }

            elif clause_type == ClauseType.DISCOUNT_RATE.value:
                discount_rate = transaction.metadata_dict.get("discount_rate")
                if discount_rate is not None:
                    parsed_discount = Decimal(str(discount_rate))
                    if parsed_discount < clause.parameter_value:
                        violation_details = {
                            "violation": "REQUIRED_DISCOUNT_NOT_APPLIED",
                            "contract_id": str(contract.id),
                            "contract_name": contract.name,
                            "clause_id": str(clause.id),
                            "clause_type": clause.clause_type,
                            "parameter_name": clause.parameter_name,
                            "expected_min_discount": float(clause.parameter_value),
                            "actual_discount": float(parsed_discount),
                        }

            elif clause_type == ClauseType.MAX_QUANTITY.value:
                quantity = transaction.metadata_dict.get("quantity")
                if quantity is not None:
                    parsed_qty = Decimal(str(quantity))
                    if parsed_qty > clause.parameter_value:
                        violation_details = {
                            "violation": "MAX_QUANTITY_EXCEEDED",
                            "contract_id": str(contract.id),
                            "contract_name": contract.name,
                            "clause_id": str(clause.id),
                            "clause_type": clause.clause_type,
                            "parameter_name": clause.parameter_name,
                            "expected_max_quantity": float(clause.parameter_value),
                            "actual_quantity": float(parsed_qty),
                        }

            if violation_details is not None:
                results.append(
                    RuleEvaluationResult(
                        rule_id=None,
                        rule_name=f"Contract: {contract.name} [{clause.clause_type}]",
                        rule_type=RuleType.CONTRACT.value,
                        severity=clause.severity,
                        account_id=transaction.account_id,
                        details=violation_details,
                        detection_method=DetectionMethod.CONTRACT.value,
                    )
                )
                logger.info(
                    "contract_clause_violation_detected",
                    contract_id=str(contract.id),
                    contract_name=contract.name,
                    clause_type=clause.clause_type,
                    transaction_ref=transaction.transaction_ref,
                    account_id=transaction.account_id,
                )

    return results


class ContractRule(BaseRule):
    """Evaluator that delegates transaction assessment to contract agreements."""

    def evaluate(self, transaction: Transaction, session: Session) -> RuleEvaluationResult | None:
        violations = evaluate_contracts_for_transaction(transaction, session)
        if not violations:
            return None
        # Return the highest severity violation among triggered contract clauses
        severity_rank = {
            Severity.LOW.value: 1,
            Severity.MEDIUM.value: 2,
            Severity.HIGH.value: 3,
            Severity.CRITICAL.value: 4,
        }
        return max(violations, key=lambda v: severity_rank.get(v.severity.upper(), 0))

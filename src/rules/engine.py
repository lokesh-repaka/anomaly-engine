from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from sqlalchemy import select

from src.config import get_settings
from src.core.constants import RuleType
from src.core.logging import get_logger
from src.models.rule import Rule
from src.mlops.prometheus_metrics import RULE_HITS
from src.rules.base import BaseRule, RuleEvaluationError, RuleEvaluationResult
from src.rules.contract import ContractRule
from src.rules.duplicate import DuplicateRule
from src.rules.frequency import FrequencyRule
from src.rules.statistical import ZScoreRule
from src.rules.threshold import ThresholdRule

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from src.models.transaction import Transaction

logger = get_logger(__name__)


class RuleEngine:
    """Orchestrates transaction evaluation across all active anomaly detection rules."""

    _RULE_MAP: ClassVar[dict[str, type[BaseRule]]] = {
        RuleType.THRESHOLD.value: ThresholdRule,
        RuleType.DUPLICATE.value: DuplicateRule,
        RuleType.FREQUENCY.value: FrequencyRule,
        RuleType.STATISTICAL.value: ZScoreRule,
        RuleType.CONTRACT.value: ContractRule,
    }

    def __init__(self, fail_open: bool | None = None) -> None:
        if fail_open is not None:
            self.fail_open = fail_open
        else:
            settings = get_settings()
            self.fail_open = getattr(settings, "RULE_ENGINE_FAIL_OPEN", True)

    def create_evaluator(self, rule: Rule) -> BaseRule | None:
        """Instantiates the appropriate evaluator subclass for a given Rule entity."""
        evaluator_cls = self._RULE_MAP.get(rule.rule_type)
        if evaluator_cls is None:
            logger.warning(
                "unsupported_rule_type",
                rule_id=str(rule.id),
                rule_name=rule.name,
                rule_type=rule.rule_type,
            )
            return None
        return evaluator_cls(rule)

    def load_active_rules(self, session: Session, tenant_id: str | None = None) -> list[Rule]:
        """Loads all currently enabled detection rules from database, scoped by tenant."""
        stmt = select(Rule).where(Rule.is_active.is_(True))
        if tenant_id is not None:
            stmt = stmt.where(Rule.tenant_id == tenant_id)
        stmt = stmt.order_by(Rule.created_at.asc())
        return list(session.scalars(stmt).all())

    def evaluate_transaction(
        self,
        transaction: Transaction,
        session: Session,
        rules: list[Rule] | None = None,
    ) -> list[RuleEvaluationResult]:
        """Evaluates a transaction against active rules and returns all detected anomalies.

        Args:
            transaction: In-flight or staged transaction record.
            session: Database session for sliding window queries.
            rules: Optional explicit list of rules to evaluate (loads active rules if None).

        Returns:
            List of RuleEvaluationResult objects for all triggered rules.
        """
        active_rules = (
            rules
            if rules is not None
            else self.load_active_rules(session, tenant_id=getattr(transaction, "tenant_id", None))
        )
        anomalies: list[RuleEvaluationResult] = []

        for rule in active_rules:
            if not rule.is_active:
                continue

            evaluator = self.create_evaluator(rule)
            if evaluator is None:
                continue

            try:
                result = evaluator.evaluate(transaction, session)
                if result is not None:
                    anomalies.append(result)
                    try:
                        RULE_HITS.labels(
                            rule_type=rule.rule_type,
                            rule_id=str(rule.id),
                            severity=result.severity,
                        ).inc()
                    except Exception:
                        pass
                    logger.info(
                        "anomaly_detected",
                        rule_id=str(rule.id),
                        rule_name=rule.name,
                        rule_type=rule.rule_type,
                        severity=result.severity,
                        account_id=transaction.account_id,
                        transaction_ref=transaction.transaction_ref,
                    )
            except Exception as exc:
                if self.fail_open:
                    logger.warning(
                        "rule_evaluation_failed_skipped",
                        rule_id=str(rule.id),
                        rule_name=rule.name,
                        error=str(exc),
                    )
                else:
                    logger.error(
                        "rule_evaluation_failed_aborted",
                        rule_id=str(rule.id),
                        rule_name=rule.name,
                        error=str(exc),
                    )
                    raise RuleEvaluationError(rule.id, rule.name, str(exc)) from exc

        return anomalies

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from src.core.constants import DetectionMethod

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from src.models.rule import Rule
    from src.models.transaction import Transaction


class RuleEvaluationError(Exception):
    """Raised when an error occurs during rule evaluation and fail-open is disabled."""

    def __init__(self, rule_id: uuid.UUID | None, rule_name: str, message: str) -> None:
        super().__init__(f"Rule '{rule_name}' ({rule_id}) evaluation failed: {message}")
        self.rule_id = rule_id
        self.rule_name = rule_name


@dataclass
class RuleEvaluationResult:
    """Encapsulates the anomaly detection output from a rule evaluation."""

    rule_id: uuid.UUID | None
    rule_name: str
    rule_type: str
    severity: str
    account_id: str
    details: dict[str, Any] = field(default_factory=dict)
    detection_method: str = DetectionMethod.RULE.value


# Alias for contract compatibility
AnomalyCreate = RuleEvaluationResult


class BaseRule(ABC):
    """Abstract base class for all detection rule evaluators."""

    def __init__(self, rule: Rule) -> None:
        self.rule = rule
        self.rule_id: uuid.UUID | None = rule.id
        self.name: str = rule.name
        self.rule_type: str = rule.rule_type
        self.severity: str = rule.severity
        self.parameters: dict[str, Any] = rule.parameters or {}

    @abstractmethod
    def evaluate(self, transaction: Transaction, session: Session) -> RuleEvaluationResult | None:
        """Evaluates a transaction against this rule.

        Returns:
            RuleEvaluationResult if a violation is detected, None otherwise.
        """
        raise NotImplementedError

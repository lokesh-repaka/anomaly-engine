from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from src.decision.schemas import DecisionResult


class BaseDecisionEngine(ABC):
    """Abstract base class for Tier 0 pluggable decision engines."""

    @abstractmethod
    def evaluate(self, transaction: dict[str, Any]) -> DecisionResult:
        """Evaluate a single transaction and return a decision result.
        
        Args:
            transaction: Dictionary of transaction fields (amount, description,
                merchant_name, category, etc.)
                
        Returns:
            DecisionResult indicating APPROVE, FLAG, or PASS_TO_PIPELINE.
        """
        ...

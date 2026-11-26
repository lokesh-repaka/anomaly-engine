from __future__ import annotations

import time
from typing import Any

from src.decision.base import BaseDecisionEngine
from src.decision.schemas import DecisionAction, DecisionResult


class MockDecisionEngine(BaseDecisionEngine):
    """Deterministic rule-based mock engine simulating Jev semantic pre-filter for testing and dev."""

    def __init__(self, confidence_threshold: float = 0.85):
        self.confidence_threshold = confidence_threshold
        self.model_name = "mock-jev-v1"

    def evaluate(self, transaction: dict[str, Any]) -> DecisionResult:
        start = time.perf_counter()
        amount = float(transaction.get("amount") or 0.0)
        description = (transaction.get("description") or "").lower()
        merchant = (transaction.get("merchant_name") or "").lower()

        # Known suspicious semantic keywords
        suspicious_keywords = ["ransomware", "crypto tumbler", "sanctioned", "shell corp", "darknet", "laundering"]
        if any(kw in description or kw in merchant for kw in suspicious_keywords):
            latency = (time.perf_counter() - start) * 1000
            return DecisionResult(
                action=DecisionAction.FLAG,
                confidence=0.98,
                reasoning="Detected high-risk semantic keywords associated with financial crimes or sanctions.",
                model_name=self.model_name,
                latency_ms=round(latency, 2),
            )

        # Micro-transactions or routine subscriptions with low amount (< $50.0)
        routine_keywords = ["spotify", "netflix", "aws monthly", "github", "coffee", "cloud subscription"]
        if amount < 50.0 and any(kw in description or kw in merchant for kw in routine_keywords):
            latency = (time.perf_counter() - start) * 1000
            return DecisionResult(
                action=DecisionAction.APPROVE,
                confidence=0.95,
                reasoning="Routine recurring software/subscription pattern identified with high confidence.",
                model_name=self.model_name,
                latency_ms=round(latency, 2),
            )

        # Everything else passes to standard multi-tier pipeline
        latency = (time.perf_counter() - start) * 1000
        return DecisionResult(
            action=DecisionAction.PASS_TO_PIPELINE,
            confidence=0.50,
            reasoning="Transaction requires multi-tier deterministic and statistical verification.",
            model_name=self.model_name,
            latency_ms=round(latency, 2),
        )

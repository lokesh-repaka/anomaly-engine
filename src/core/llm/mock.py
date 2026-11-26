from __future__ import annotations

import asyncio
from typing import Any

from src.core.errors import LLMClientError
from src.core.llm.base import BaseLLMClient, LLMExplanationResult


class MockLLMClient(BaseLLMClient):
    """Deterministic, high-fidelity mock LLM client for offline development, local runs, and CI."""

    def __init__(
        self,
        simulate_timeout: bool = False,
        simulate_error: bool = False,
        latency_seconds: float = 0.0,
    ) -> None:
        self.simulate_timeout = simulate_timeout
        self.simulate_error = simulate_error
        self.latency_seconds = latency_seconds

    def get_provider_name(self) -> str:
        return "MOCK"

    async def generate_explanation(
        self,
        prompt: str,
        context: dict[str, Any] | None = None,
    ) -> LLMExplanationResult:
        if self.latency_seconds > 0:
            await asyncio.sleep(self.latency_seconds)

        if self.simulate_timeout:
            raise LLMClientError(
                detail="Mock LLM provider timed out after configured deadline",
                code="LLM_TIMEOUT",
            )

        if self.simulate_error:
            raise LLMClientError(
                detail="Mock LLM provider simulated service unavailability",
                code="LLM_SERVICE_UNAVAILABLE",
            )

        ctx = context or {}
        anomaly = ctx.get("anomaly") or {}
        transaction = ctx.get("transaction") or {}
        method = anomaly.get("detection_method", "RULE")
        details = anomaly.get("details") or {}
        amount = transaction.get("amount", "unknown")
        currency = transaction.get("currency", "USD")
        account_id = transaction.get("account_id", "this account")

        # Generate specialized financial narrative based on detection tier
        if method == "CONTRACT":
            violation = details.get("clause_type") or details.get("violation", "MAX_AMOUNT")
            limit = details.get("limit_value") or details.get("clause_limit", "contract ceiling")
            explanation = (
                f"Transaction for {amount} {currency} breaches contract clause '{violation}' "
                f"(limit of {limit}). Invoiced amount exceeds agreed contractual terms."
            )
            risk = "CRITICAL"
            action = (
                "Hold invoice payment immediately and contact procurement to "
                "verify negotiated rate amendment."
            )

        elif method == "STATISTICAL":
            z_score = details.get("z_score", 3.0)
            mean = details.get("historical_mean", 100.0)
            explanation = (
                f"Transaction amount of {amount} {currency} represents a statistical outlier "
                f"(Z-Score: {z_score:.2f}) relative to baseline mean of {mean:.2f} {currency} "
                f"for {account_id}."
            )
            risk = "HIGH"
            action = (
                "Review recent ledger trends for account to confirm whether deviation "
                "represents legitimate expansion."
            )

        elif method == "ML":
            score = details.get("anomaly_score", -0.25)
            explanation = (
                f"Unsupervised Isolation Forest flagged transaction with anomalous profile "
                f"(anomaly score: {score:.3f}). Velocity and amount ratios diverge sharply."
            )
            risk = "HIGH"
            action = "Dispatch secondary audit inquiry to account manager for manual confirmation."

        elif method == "RULE" and details.get("rule_type") == "DUPLICATE":
            matched = details.get("matched_transaction_ref", "earlier transaction")
            window = details.get("window_minutes", 10)
            explanation = (
                f"Potential duplicate transaction detected matching {matched} within {window}m. "
                f"Account was charged {amount} {currency} in quick succession."
            )
            risk = "HIGH"
            action = (
                "Check payment gateway logs for double-processing or accidental retry submissions."
            )

        else:
            rule_name = anomaly.get("rule_name", "Threshold Rule")
            limit = details.get("max_amount", "configured limit")
            explanation = (
                f"Transaction of {amount} {currency} violates '{rule_name}', "
                f"exceeding limit of {limit}."
            )
            risk = anomaly.get("severity", "MEDIUM")
            action = (
                "Verify approval signatures for expenditure against corporate authorization limits."
            )

        # Synthetic token estimates based on character count
        prompt_tokens = max(15, len(prompt) // 4)
        completion_tokens = max(10, len(explanation) // 4)

        return LLMExplanationResult(
            explanation_text=explanation,
            risk_assessment=risk,
            recommended_action=action,
            provider="MOCK",
            model="mock-deterministic-v1",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            raw_response={"mock": True, "method": method, "details": details},
        )

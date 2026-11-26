from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from typing import TYPE_CHECKING, Any

from src.core.llm.base import LLMExplanationResult

if TYPE_CHECKING:
    from src.models.anomaly import Anomaly
    from src.models.transaction import Transaction


def compute_anomaly_cache_key(
    anomaly: Anomaly | dict[str, Any],
    transaction: Transaction | dict[str, Any] | None = None,
) -> str:
    """Computes a deterministic SHA-256 cache key based on the normalized anomaly signature.

    Identical anomaly violations (same rule, contract clause, category, or statistical bucket)
    produce the exact same hash, allowing safe explanation reuse across duplicate patterns.
    """
    # Normalize anomaly inputs
    if isinstance(anomaly, dict):
        detection_method = str(anomaly.get("detection_method", "RULE")).upper()
        severity = str(anomaly.get("severity", "MEDIUM")).upper()
        details = dict(anomaly.get("details", {}))
        rule_name = anomaly.get("rule_name")
    else:
        detection_method = anomaly.detection_method.upper()
        severity = anomaly.severity.upper()
        details = dict(anomaly.details) if anomaly.details else {}
        rule_name = anomaly.rule_name if hasattr(anomaly, "rule_name") else None

    # Normalize transaction inputs
    category = None
    vendor_id = None
    if transaction is not None:
        if isinstance(transaction, dict):
            cat_val = transaction.get("category")
            category = str(cat_val).upper() if cat_val else None
            m_val = transaction.get("merchant_name")
            vendor_id = str(m_val) if m_val else None
        else:
            category = transaction.category.upper() if transaction.category else None
            vendor_id = transaction.merchant_name if transaction.merchant_name else None

    sig: dict[str, Any] = {
        "detection_method": detection_method,
        "severity": severity,
    }

    if detection_method == "RULE":
        sig["rule_name"] = rule_name or details.get("rule_name")
        sig["rule_type"] = details.get("rule_type")
        sig["threshold"] = details.get("threshold")
        if category:
            sig["category"] = category

    elif detection_method == "CONTRACT":
        sig["clause_type"] = details.get("clause_type")
        sig["contract_name"] = details.get("contract_name")
        sig["vendor_id"] = details.get("vendor_id") or vendor_id
        sig["threshold"] = details.get("threshold")

    elif detection_method == "STATISTICAL":
        z_score = details.get("z_score")
        sig["z_score_bucket"] = round(float(z_score), 1) if z_score is not None else None
        if category:
            sig["category"] = category

    elif detection_method == "ML":
        score = details.get("score")
        sig["ml_score_bucket"] = round(float(score), 2) if score is not None else None
        sig["feature_count"] = len(details.get("features", {}))

    else:
        # Fallback signature
        sig["details_keys"] = sorted(details.keys())
        if category:
            sig["category"] = category

    canonical_json = json.dumps(sig, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def calculate_token_cost(
    provider: str,
    model: str,
    prompt_tokens: int | None,
    completion_tokens: int | None,
) -> float:
    """Calculates estimated API cost in USD based on provider pricing tiers."""
    p_tokens = prompt_tokens or 0
    c_tokens = completion_tokens or 0
    provider_upper = provider.upper()

    if provider_upper == "GEMINI":
        # Gemini 1.5 Flash: $0.075 / 1M input, $0.30 / 1M output
        cost = (p_tokens * 0.075 / 1_000_000) + (c_tokens * 0.30 / 1_000_000)
    elif provider_upper == "OPENAI":
        # GPT-4o-mini: $0.15 / 1M input, $0.60 / 1M output
        cost = (p_tokens * 0.15 / 1_000_000) + (c_tokens * 0.60 / 1_000_000)
    else:
        # Mock / In-house
        cost = 0.0

    return round(cost, 6)


class ExplanationCache:
    """Thread-safe in-memory LRU cache storing recent LLM explanations by cache_key."""

    def __init__(self, max_size: int = 1000) -> None:
        self.max_size = max_size
        self._cache: OrderedDict[str, LLMExplanationResult] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> LLMExplanationResult | None:
        with self._lock:
            if key not in self._cache:
                return None
            self._cache.move_to_end(key)
            return self._cache[key]

    def set(self, key: str, value: LLMExplanationResult) -> None:
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
            self._cache[key] = value
            if len(self._cache) > self.max_size:
                self._cache.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._cache)


# Global singleton instance
explanation_cache = ExplanationCache()

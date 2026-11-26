from __future__ import annotations

from src.core.llm.base import LLMExplanationResult
from src.services.explanation_cache import (
    ExplanationCache,
    calculate_token_cost,
    compute_anomaly_cache_key,
)


def test_deterministic_cache_key_generation() -> None:
    anomaly1 = {
        "detection_method": "RULE",
        "severity": "HIGH",
        "rule_name": "High Spend",
        "details": {"rule_type": "THRESHOLD", "threshold": 5000.0},
    }
    txn1 = {"category": "SOFTWARE", "merchant_name": "SaaS Corp"}

    key1 = compute_anomaly_cache_key(anomaly1, txn1)
    key2 = compute_anomaly_cache_key(anomaly1, txn1)

    assert key1 == key2
    assert len(key1) == 64  # SHA-256 hex digest length

    # Modifying threshold changes the cache key
    anomaly2 = {
        "detection_method": "RULE",
        "severity": "HIGH",
        "rule_name": "High Spend",
        "details": {"rule_type": "THRESHOLD", "threshold": 10000.0},
    }
    key3 = compute_anomaly_cache_key(anomaly2, txn1)
    assert key1 != key3

    # Modifying category changes the cache key
    txn2 = {"category": "HARDWARE", "merchant_name": "SaaS Corp"}
    key4 = compute_anomaly_cache_key(anomaly1, txn2)
    assert key1 != key4


def test_cache_key_across_detection_methods() -> None:
    # Contract clause
    contract_anomaly = {
        "detection_method": "CONTRACT",
        "severity": "CRITICAL",
        "details": {
            "clause_type": "MAX_AMOUNT",
            "contract_name": "Enterprise SLA",
            "vendor_id": "CloudVendor",
            "threshold": 10000.0,
        },
    }
    contract_key = compute_anomaly_cache_key(contract_anomaly)
    assert len(contract_key) == 64

    # Statistical Z-Score (bucketed to 1 decimal place)
    stat_anomaly_1 = {
        "detection_method": "STATISTICAL",
        "severity": "HIGH",
        "details": {"z_score": 3.42},
    }
    stat_anomaly_2 = {
        "detection_method": "STATISTICAL",
        "severity": "HIGH",
        "details": {"z_score": 3.44},
    }
    stat_anomaly_3 = {
        "detection_method": "STATISTICAL",
        "severity": "HIGH",
        "details": {"z_score": 4.10},
    }
    stat_txn = {"category": "MARKETING"}

    key_stat_1 = compute_anomaly_cache_key(stat_anomaly_1, stat_txn)
    key_stat_2 = compute_anomaly_cache_key(stat_anomaly_2, stat_txn)
    key_stat_3 = compute_anomaly_cache_key(stat_anomaly_3, stat_txn)

    # Both 3.42 and 3.44 round to 3.4 and share the same pattern hash
    assert key_stat_1 == key_stat_2
    # 4.10 yields a distinct hash
    assert key_stat_1 != key_stat_3

    # ML Isolation Forest (bucketed to 2 decimal places)
    ml_anomaly_1 = {
        "detection_method": "ML",
        "severity": "CRITICAL",
        "details": {"score": -0.152, "features": {"f1": 1.0, "f2": 2.0}},
    }
    ml_anomaly_2 = {
        "detection_method": "ML",
        "severity": "CRITICAL",
        "details": {"score": -0.154, "features": {"f1": 1.0, "f2": 2.0}},
    }
    ml_key_1 = compute_anomaly_cache_key(ml_anomaly_1)
    ml_key_2 = compute_anomaly_cache_key(ml_anomaly_2)
    assert ml_key_1 == ml_key_2


def test_in_memory_lru_cache_lifecycle() -> None:
    cache = ExplanationCache(max_size=2)
    assert cache.size() == 0
    assert cache.get("missing_key") is None

    result1 = LLMExplanationResult(
        explanation_text="Explanation 1",
        risk_assessment="HIGH",
        recommended_action="Action 1",
        provider="mock",
        model="mock-v1",
        prompt_tokens=100,
        completion_tokens=25,
    )
    result2 = LLMExplanationResult(
        explanation_text="Explanation 2",
        risk_assessment="CRITICAL",
        recommended_action="Action 2",
        provider="mock",
        model="mock-v1",
    )
    result3 = LLMExplanationResult(
        explanation_text="Explanation 3",
        risk_assessment="LOW",
        recommended_action="Action 3",
        provider="mock",
        model="mock-v1",
    )

    cache.set("key1", result1)
    cache.set("key2", result2)
    assert cache.size() == 2
    assert cache.get("key1") == result1

    # Adding a 3rd item evicts the least recently used item (key2, because key1 was accessed above)
    cache.set("key3", result3)
    assert cache.size() == 2
    assert cache.get("key1") == result1
    assert cache.get("key3") == result3
    assert cache.get("key2") is None

    # Clear empties cache
    cache.clear()
    assert cache.size() == 0


def test_token_cost_calculation() -> None:
    # Gemini pricing: $0.075 / 1M input, $0.30 / 1M output
    gemini_cost = calculate_token_cost(
        provider="gemini",
        model="gemini-1.5-flash",
        prompt_tokens=1_000_000,
        completion_tokens=1_000_000,
    )
    assert gemini_cost == 0.375

    # OpenAI pricing: $0.15 / 1M input, $0.60 / 1M output
    openai_cost = calculate_token_cost(
        provider="openai",
        model="gpt-4o-mini",
        prompt_tokens=1_000_000,
        completion_tokens=1_000_000,
    )
    assert openai_cost == 0.75

    # Mock provider cost is 0.0
    mock_cost = calculate_token_cost(
        provider="mock",
        model="mock-v1",
        prompt_tokens=500,
        completion_tokens=100,
    )
    assert mock_cost == 0.0

    # None token handling
    none_cost = calculate_token_cost(
        provider="gemini",
        model="gemini-1.5-flash",
        prompt_tokens=None,
        completion_tokens=None,
    )
    assert none_cost == 0.0

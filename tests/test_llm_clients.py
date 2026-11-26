from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from src.config import Settings
from src.core.errors import LLMClientError
from src.core.llm.base import LLMExplanationResult
from src.core.llm.factory import get_llm_client
from src.core.llm.gemini import GeminiClient
from src.core.llm.mock import MockLLMClient
from src.core.llm.openai import OpenAIClient
from src.core.llm.prompts import SYSTEM_ANALYST_PROMPT, format_anomaly_prompt


@pytest.mark.asyncio
async def test_mock_llm_client_threshold_rule_anomaly() -> None:
    client = MockLLMClient()
    assert client.get_provider_name() == "MOCK"

    prompt = "Test prompt for threshold violation"
    context = {
        "anomaly": {
            "detection_method": "RULE",
            "rule_name": "High Value Spend",
            "severity": "HIGH",
            "details": {"rule_type": "THRESHOLD", "max_amount": 5000.00},
        },
        "transaction": {
            "transaction_ref": "TXN-101",
            "account_id": "ACC-01",
            "amount": 7500.00,
            "currency": "USD",
        },
    }

    result = await client.generate_explanation(prompt, context=context)
    assert isinstance(result, LLMExplanationResult)
    assert result.provider == "MOCK"
    assert result.model == "mock-deterministic-v1"
    assert "High Value Spend" in result.explanation_text
    assert "7500.0" in result.explanation_text
    assert result.risk_assessment == "HIGH"
    assert result.prompt_tokens is not None and result.prompt_tokens > 0
    assert result.completion_tokens is not None and result.completion_tokens > 0


@pytest.mark.asyncio
async def test_mock_llm_client_contract_clause_anomaly() -> None:
    client = MockLLMClient()
    context = {
        "anomaly": {
            "detection_method": "CONTRACT",
            "severity": "CRITICAL",
            "details": {
                "clause_type": "MAX_AMOUNT",
                "limit_value": 8000.00,
                "contract_name": "Cloud Agreement",
            },
        },
        "transaction": {
            "transaction_ref": "TXN-CONTRACT-1",
            "amount": 12000.00,
            "currency": "USD",
        },
    }

    result = await client.generate_explanation("Contract prompt", context=context)
    assert "breaches contract clause 'MAX_AMOUNT'" in result.explanation_text
    assert result.risk_assessment == "CRITICAL"
    assert "Hold invoice payment immediately" in result.recommended_action


@pytest.mark.asyncio
async def test_mock_llm_client_statistical_zscore_anomaly() -> None:
    client = MockLLMClient()
    context = {
        "anomaly": {
            "detection_method": "STATISTICAL",
            "severity": "HIGH",
            "details": {
                "z_score": 4.52,
                "historical_mean": 120.00,
                "historical_std": 15.00,
                "sample_count": 28,
            },
        },
        "transaction": {
            "account_id": "ACC-STAT",
            "amount": 1800.00,
            "currency": "USD",
        },
    }

    result = await client.generate_explanation("Statistical prompt", context=context)
    assert "statistical outlier (Z-Score: 4.52)" in result.explanation_text
    assert result.risk_assessment == "HIGH"
    assert "Review recent ledger trends" in result.recommended_action


@pytest.mark.asyncio
async def test_mock_llm_client_ml_anomaly() -> None:
    client = MockLLMClient()
    context = {
        "anomaly": {
            "detection_method": "ML",
            "severity": "HIGH",
            "details": {"anomaly_score": -0.285},
        },
        "transaction": {"amount": 3400.00, "currency": "USD"},
    }

    result = await client.generate_explanation("ML prompt", context=context)
    assert "Unsupervised Isolation Forest flagged transaction" in result.explanation_text
    assert "-0.285" in result.explanation_text
    assert result.risk_assessment == "HIGH"


@pytest.mark.asyncio
async def test_mock_llm_client_duplicate_rule_anomaly() -> None:
    client = MockLLMClient()
    context = {
        "anomaly": {
            "detection_method": "RULE",
            "details": {
                "rule_type": "DUPLICATE",
                "matched_transaction_ref": "TXN-ORIGINAL-99",
                "window_minutes": 10,
            },
        },
        "transaction": {"amount": 250.00, "currency": "USD"},
    }

    result = await client.generate_explanation("Duplicate prompt", context=context)
    assert "Potential duplicate transaction detected" in result.explanation_text
    assert "TXN-ORIGINAL-99" in result.explanation_text
    assert "Check payment gateway logs" in result.recommended_action


@pytest.mark.asyncio
async def test_mock_llm_client_timeout_and_error_simulation() -> None:
    timeout_client = MockLLMClient(simulate_timeout=True)
    with pytest.raises(LLMClientError) as exc_info:
        await timeout_client.generate_explanation("prompt")
    assert exc_info.value.code == "LLM_TIMEOUT"

    error_client = MockLLMClient(simulate_error=True)
    with pytest.raises(LLMClientError) as exc_info2:
        await error_client.generate_explanation("prompt")
    assert exc_info2.value.code == "LLM_SERVICE_UNAVAILABLE"


def test_format_anomaly_prompt_contains_all_metadata() -> None:
    anomaly: dict[str, Any] = {
        "detection_method": "CONTRACT",
        "severity": "CRITICAL",
        "rule_name": "Vendor Clause Compliance",
        "details": {
            "clause_type": "MAX_UNIT_PRICE",
            "contract_name": "Hardware Agreement 2026",
            "limit_value": "450.00",
            "unit_price": 750.00,
        },
    }
    transaction: dict[str, Any] = {
        "transaction_ref": "TXN-HARDWARE-001",
        "account_id": "ACC-CORP-42",
        "amount": "15000.00",
        "currency": "USD",
        "category": "HARDWARE",
        "merchant_name": "ServerSupplyCorp",
        "occurred_at": "2026-09-17T14:30:00Z",
        "metadata": {"unit_price": 750.00, "quantity": 20},
    }

    prompt = format_anomaly_prompt(anomaly, transaction, context={"audit_flag": "SOX_TEST"})

    assert "TXN-HARDWARE-001" in prompt
    assert "ACC-CORP-42" in prompt
    assert "15000.00 USD" in prompt
    assert "HARDWARE" in prompt
    assert "ServerSupplyCorp" in prompt
    assert "CONTRACT" in prompt
    assert "CRITICAL" in prompt
    assert "MAX_UNIT_PRICE" in prompt
    assert "Hardware Agreement 2026" in prompt
    assert "450.00" in prompt
    assert "SOX_TEST" in prompt
    assert "Principal Financial Fraud Investigator" in SYSTEM_ANALYST_PROMPT
    assert "explanation_text" in SYSTEM_ANALYST_PROMPT


def test_format_anomaly_prompt_statistical_and_ml_and_rules() -> None:
    # Statistical
    stat_prompt = format_anomaly_prompt(
        anomaly={
            "detection_method": "STATISTICAL",
            "severity": "HIGH",
            "details": {
                "z_score": 4.1,
                "historical_mean": 100.0,
                "historical_std": 10.0,
                "sample_count": 15,
            },
        },
        transaction={"transaction_ref": "TXN-STAT-1"},
    )
    assert "Z-Score: 4.1" in stat_prompt
    assert "Baseline Sample Size: 15" in stat_prompt

    # ML
    ml_prompt = format_anomaly_prompt(
        anomaly={
            "detection_method": "ML",
            "severity": "CRITICAL",
            "details": {"anomaly_score": -0.32, "features": {"amount_log": 8.5}},
        },
        transaction={"transaction_ref": "TXN-ML-1"},
    )
    assert "Isolation Forest Anomaly Score: -0.32" in ml_prompt
    assert "amount_log" in ml_prompt

    # Duplicate Rule
    dup_prompt = format_anomaly_prompt(
        anomaly={
            "detection_method": "RULE",
            "details": {
                "rule_type": "DUPLICATE",
                "matched_transaction_ref": "TXN-PREV",
                "window_minutes": 15,
            },
        },
        transaction={"transaction_ref": "TXN-DUP-1"},
    )
    assert "Duplicate Reference: TXN-PREV" in dup_prompt
    assert "15 minutes" in dup_prompt

    # Threshold Rule
    thresh_prompt = format_anomaly_prompt(
        anomaly={
            "detection_method": "RULE",
            "details": {"rule_type": "THRESHOLD", "max_amount": 10000.00},
        },
        transaction={"transaction_ref": "TXN-THRESH-1"},
    )
    assert "Configured Threshold: 10000.0" in thresh_prompt


@pytest.mark.asyncio
async def test_gemini_client_success_mocked_http() -> None:
    mock_payload = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps(
                                {
                                    "explanation_text": "Spike in advertising spend.",
                                    "risk_assessment": "HIGH",
                                    "recommended_action": "Request billing confirmation.",
                                }
                            )
                        }
                    ]
                }
            }
        ],
        "usageMetadata": {
            "promptTokenCount": 112,
            "candidatesTokenCount": 35,
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "generativelanguage.googleapis.com"
        assert request.url.params.get("key") == "fake-gemini-key"
        return httpx.Response(200, json=mock_payload)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = GeminiClient(
            api_key="fake-gemini-key",
            model="gemini-1.5-flash",
            http_client=http_client,
        )
        assert client.get_provider_name() == "GEMINI"

        result = await client.generate_explanation("Test prompt")
        assert result.provider == "GEMINI"
        assert result.model == "gemini-1.5-flash"
        assert result.explanation_text == "Spike in advertising spend."
        assert result.risk_assessment == "HIGH"
        assert result.prompt_tokens == 112
        assert result.completion_tokens == 35


@pytest.mark.asyncio
async def test_gemini_client_error_and_timeout_handling() -> None:
    def error_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal Server Error from Gemini")

    transport = httpx.MockTransport(error_handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = GeminiClient(api_key="fake-key", http_client=http_client)
        with pytest.raises(LLMClientError) as exc_info:
            await client.generate_explanation("prompt")
        assert exc_info.value.code == "GEMINI_API_ERROR"
        assert exc_info.value.status_code == 502


@pytest.mark.asyncio
async def test_openai_client_success_mocked_http() -> None:
    mock_payload = {
        "choices": [
            {
                "message": {
                    "content": json.dumps(
                        {
                            "explanation_text": "High duplicate velocity detected.",
                            "risk_assessment": "CRITICAL",
                            "recommended_action": "Freeze target account immediately.",
                        }
                    )
                }
            }
        ],
        "usage": {
            "prompt_tokens": 95,
            "completion_tokens": 28,
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.openai.com"
        assert request.headers.get("Authorization") == "Bearer fake-openai-key"
        return httpx.Response(200, json=mock_payload)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = OpenAIClient(
            api_key="fake-openai-key",
            model="gpt-4o-mini",
            http_client=http_client,
        )
        assert client.get_provider_name() == "OPENAI"

        result = await client.generate_explanation("Test prompt")
        assert result.provider == "OPENAI"
        assert result.model == "gpt-4o-mini"
        assert result.explanation_text == "High duplicate velocity detected."
        assert result.risk_assessment == "CRITICAL"
        assert result.prompt_tokens == 95
        assert result.completion_tokens == 28


@pytest.mark.asyncio
async def test_openai_client_rate_limit_handling() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="Rate limit exceeded. Quota reached.")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = OpenAIClient(api_key="fake-key", http_client=http_client)
        with pytest.raises(LLMClientError) as exc_info:
            await client.generate_explanation("prompt")
        assert exc_info.value.code == "OPENAI_API_ERROR"
        assert exc_info.value.status_code == 429


def test_get_llm_client_factory_resolution() -> None:
    # 1. Default MOCK setting
    s_mock = Settings(LLM_PROVIDER="MOCK")
    c1 = get_llm_client(s_mock)
    assert isinstance(c1, MockLLMClient)
    assert c1.get_provider_name() == "MOCK"

    # 2. GEMINI with API key
    s_gemini = Settings(
        LLM_PROVIDER="GEMINI",
        GEMINI_API_KEY="my-gemini-key",
        LLM_MODEL="gemini-1.5-pro",
    )
    c2 = get_llm_client(s_gemini)
    assert isinstance(c2, GeminiClient)
    assert c2.get_provider_name() == "GEMINI"
    assert c2.model == "gemini-1.5-pro"

    # 3. GEMINI without key falls back safely to MOCK
    s_gemini_no_key = Settings(LLM_PROVIDER="GEMINI", GEMINI_API_KEY=None)
    c3 = get_llm_client(s_gemini_no_key)
    assert isinstance(c3, MockLLMClient)

    # 4. OPENAI with API key
    s_openai = Settings(
        LLM_PROVIDER="OPENAI",
        OPENAI_API_KEY="my-openai-key",
        LLM_MODEL="gpt-4o",
    )
    c4 = get_llm_client(s_openai)
    assert isinstance(c4, OpenAIClient)
    assert c4.get_provider_name() == "OPENAI"
    assert c4.model == "gpt-4o"

    # 5. OPENAI without key falls back safely to MOCK
    s_openai_no_key = Settings(LLM_PROVIDER="OPENAI", OPENAI_API_KEY=None)
    c5 = get_llm_client(s_openai_no_key)
    assert isinstance(c5, MockLLMClient)


def test_client_init_requires_api_key() -> None:
    with pytest.raises(ValueError, match="Gemini API key is required"):
        GeminiClient(api_key="")

    with pytest.raises(ValueError, match="OpenAI API key is required"):
        OpenAIClient(api_key="")


@pytest.mark.asyncio
async def test_gemini_client_fallback_on_unstructured_text() -> None:
    mock_payload = {
        "candidates": [
            {"content": {"parts": [{"text": "Plain text narrative without JSON structure"}]}}
        ]
    }
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=mock_payload))
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = GeminiClient(api_key="key", http_client=http_client)
        res = await client.generate_explanation("prompt")
        assert "Plain text narrative" in res.explanation_text
        assert res.risk_assessment == "MEDIUM"


@pytest.mark.asyncio
async def test_openai_client_fallback_on_unstructured_text() -> None:
    mock_payload = {
        "choices": [{"message": {"content": "Plain text narrative without JSON formatting"}}]
    }
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=mock_payload))
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = OpenAIClient(api_key="key", http_client=http_client)
        res = await client.generate_explanation("prompt")
        assert "Plain text narrative" in res.explanation_text
        assert res.risk_assessment == "MEDIUM"


@pytest.mark.asyncio
async def test_gemini_client_empty_candidates() -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"candidates": []}))
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = GeminiClient(api_key="key", http_client=http_client)
        with pytest.raises(LLMClientError) as exc:
            await client.generate_explanation("prompt")
        assert exc.value.code == "GEMINI_EMPTY_RESPONSE"


@pytest.mark.asyncio
async def test_openai_client_empty_choices() -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": []}))
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = OpenAIClient(api_key="key", http_client=http_client)
        with pytest.raises(LLMClientError) as exc:
            await client.generate_explanation("prompt")
        assert exc.value.code == "OPENAI_EMPTY_CHOICES"


def test_tensorzero_factory_routing() -> None:
    from src.core.llm.tensorzero import TensorZeroClient

    s_tz = Settings(LLM_PROVIDER="TENSORZERO", TENSORZERO_CONFIG_FILE="config/tensorzero.toml")
    c = get_llm_client(s_tz)
    assert isinstance(c, TensorZeroClient)
    assert c.get_provider_name() == "TENSORZERO"


@pytest.mark.asyncio
async def test_tensorzero_generate_explanation_mocked() -> None:
    from unittest.mock import MagicMock
    from src.core.llm.tensorzero import TensorZeroClient

    client = TensorZeroClient(config_file="config/tensorzero.toml")

    mock_gateway = MagicMock()
    mock_block = MagicMock()
    mock_block.type = "text"
    mock_block.text = (
        '{"explanation_text": "High risk transfer to unverified vendor", '
        '"risk_assessment": "CRITICAL", "recommended_action": "Freeze account"}'
    )
    mock_response = MagicMock()
    mock_response.content = [mock_block]
    mock_response.usage.input_tokens = 120
    mock_response.usage.output_tokens = 45
    mock_response.variant_name = "default"
    mock_response.inference_id = "test-inf-123"
    mock_response.episode_id = "test-ep-456"

    mock_gateway.inference.return_value = mock_response
    client._gateway = mock_gateway

    res = await client.generate_explanation("Analyze transaction")
    assert res.provider == "TENSORZERO"
    assert res.risk_assessment == "CRITICAL"
    assert "High risk transfer" in res.explanation_text
    assert res.recommended_action == "Freeze account"
    assert res.prompt_tokens == 120
    assert res.completion_tokens == 45

from __future__ import annotations

import json
from typing import Any

import httpx

from src.core.errors import LLMClientError
from src.core.llm.base import BaseLLMClient, LLMExplanationResult
from src.core.llm.prompts import SYSTEM_ANALYST_PROMPT
from src.core.logging import get_logger

logger = get_logger(__name__)


class GroqClient(BaseLLMClient):
    """Client for Groq's high-speed LPU inference API via OpenAI-compatible endpoint."""

    def __init__(
        self,
        api_key: str,
        model: str = "openai/gpt-oss-120b",
        timeout_seconds: float = 10.0,
        base_url: str = "https://api.groq.com/openai/v1",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("Groq API key is required")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.base_url = base_url.rstrip("/")
        self._external_client = http_client

    def get_provider_name(self) -> str:
        return "GROQ"

    async def generate_explanation(
        self,
        prompt: str,
        context: dict[str, Any] | None = None,
    ) -> LLMExplanationResult:
        url = f"{self.base_url}/chat/completions"

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_ANALYST_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        try:
            if self._external_client:
                response = await self._external_client.post(
                    url, json=payload, headers=headers, timeout=self.timeout_seconds
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    response = await client.post(url, json=payload, headers=headers)

            if response.status_code != 200:
                raise LLMClientError(
                    f"Groq API returned HTTP {response.status_code}: {response.text}",
                    provider="GROQ",
                    code="GROQ_API_ERROR",
                )

            data = response.json()
            choices = data.get("choices", [])
            if not choices:
                raise LLMClientError(
                    "Groq API returned empty choices array",
                    provider="GROQ",
                    code="GROQ_EMPTY_RESPONSE",
                )

            raw_text = choices[0].get("message", {}).get("content", "")
            try:
                parsed_json = json.loads(raw_text)
            except Exception:
                # Defensive parsing if model wrapped in markdown
                cleaned = raw_text.strip()
                if cleaned.startswith("```json"):
                    cleaned = cleaned[7:]
                if cleaned.startswith("```"):
                    cleaned = cleaned[3:]
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]
                try:
                    parsed_json = json.loads(cleaned.strip())
                except Exception:
                    parsed_json = {"explanation_text": raw_text.strip()}

            prompt_tokens = data.get("usage", {}).get("prompt_tokens", 0)
            completion_tokens = data.get("usage", {}).get("completion_tokens", 0)

            explanation = (
                parsed_json.get("explanation_text")
                or parsed_json.get("summary")
                or raw_text.strip()
            )
            risk = str(parsed_json.get("risk_assessment", "HIGH")).upper()
            action = (
                parsed_json.get("recommended_action")
                or "Hold transaction for compliance review."
            )

            return LLMExplanationResult(
                explanation_text=explanation,
                risk_assessment=risk,
                recommended_action=action,
                provider="GROQ",
                model=self.model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                raw_response=data,
            )

        except httpx.TimeoutException as exc:
            raise LLMClientError(
                f"Groq API request timed out after {self.timeout_seconds}s",
                provider="GROQ",
                code="GROQ_TIMEOUT",
            ) from exc
        except httpx.ConnectError as exc:
            raise LLMClientError(
                f"Failed to connect to Groq API: {exc}",
                provider="GROQ",
                code="GROQ_CONNECTION_ERROR",
            ) from exc
        except json.JSONDecodeError as exc:
            raise LLMClientError(
                f"Failed to parse Groq JSON response: {exc}",
                provider="GROQ",
                code="GROQ_PARSE_ERROR",
            ) from exc

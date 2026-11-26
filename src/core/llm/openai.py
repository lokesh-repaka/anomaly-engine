from __future__ import annotations

import json
from typing import Any

import httpx

from src.core.errors import LLMClientError
from src.core.llm.base import BaseLLMClient, LLMExplanationResult
from src.core.llm.prompts import SYSTEM_ANALYST_PROMPT
from src.core.logging import get_logger

logger = get_logger(__name__)


class OpenAIClient(BaseLLMClient):
    """Client for OpenAI and OpenAI-compatible models via lightweight native async HTTP."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        timeout_seconds: float = 10.0,
        base_url: str = "https://api.openai.com/v1",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("OpenAI API key is required")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.base_url = base_url.rstrip("/")
        self._external_client = http_client

    def get_provider_name(self) -> str:
        return "OPENAI"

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
            if self._external_client is not None:
                resp = await self._external_client.post(
                    url, json=payload, headers=headers, timeout=self.timeout_seconds
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    resp = await client.post(url, json=payload, headers=headers)

            if resp.status_code != 200:
                logger.error(
                    "openai_api_error",
                    status_code=resp.status_code,
                    response_body=resp.text[:500],
                )
                raise LLMClientError(
                    detail=f"OpenAI API error ({resp.status_code}): {resp.text[:200]}",
                    code="OPENAI_API_ERROR",
                    status_code=502 if resp.status_code != 429 else 429,
                )

            data = resp.json()
            choices = data.get("choices") or []
            if not choices:
                raise LLMClientError(
                    detail="OpenAI returned empty choices list",
                    code="OPENAI_EMPTY_CHOICES",
                )

            message = choices[0].get("message") or {}
            content = message.get("content", "").strip()
            parsed_json = self._extract_json(content)

            usage = data.get("usage") or {}
            prompt_tokens = usage.get("prompt_tokens")
            completion_tokens = usage.get("completion_tokens")

            return LLMExplanationResult(
                explanation_text=parsed_json.get(
                    "explanation_text", "Anomalous financial transaction detected."
                ),
                risk_assessment=parsed_json.get("risk_assessment", "MEDIUM").upper(),
                recommended_action=parsed_json.get(
                    "recommended_action", "Review transaction details."
                ),
                provider="OPENAI",
                model=self.model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                raw_response=data,
            )

        except httpx.TimeoutException as exc:
            logger.warning("openai_timeout", timeout=self.timeout_seconds, error=str(exc))
            raise LLMClientError(
                detail=f"OpenAI API timed out after {self.timeout_seconds}s",
                code="OPENAI_TIMEOUT",
                status_code=504,
            ) from exc
        except httpx.RequestError as exc:
            logger.error("openai_request_error", error=str(exc))
            raise LLMClientError(
                detail=f"Failed to communicate with OpenAI API: {exc!s}",
                code="OPENAI_CONNECTION_ERROR",
                status_code=502,
            ) from exc

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any]:
        """Defensively parses JSON from LLM output, stripping markdown code fences if present."""
        cleaned = text.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        elif cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()

        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

        return {
            "explanation_text": text[:300],
            "risk_assessment": "MEDIUM",
            "recommended_action": "Review transaction details.",
        }

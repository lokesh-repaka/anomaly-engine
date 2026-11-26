from __future__ import annotations

import json
from typing import Any

import httpx

from src.core.errors import LLMClientError
from src.core.llm.base import BaseLLMClient, LLMExplanationResult
from src.core.llm.prompts import SYSTEM_ANALYST_PROMPT
from src.core.logging import get_logger

logger = get_logger(__name__)


class GeminiClient(BaseLLMClient):
    """Client for Google Gemini models via lightweight native async HTTP."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.1-flash-lite",
        timeout_seconds: float = 10.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("Gemini API key is required")
        self.api_key = api_key
        if not model or "llama" in model:
            self.model = "gemini-3.1-flash-lite"
        else:
            self.model = model
        self.timeout_seconds = timeout_seconds
        self._external_client = http_client

    def get_provider_name(self) -> str:
        return "GEMINI"

    async def generate_explanation(
        self,
        prompt: str,
        context: dict[str, Any] | None = None,
    ) -> LLMExplanationResult:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )

        payload = {
            "system_instruction": {"parts": [{"text": SYSTEM_ANALYST_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "response_mime_type": "application/json",
            },
        }

        headers = {"Content-Type": "application/json"}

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
                    "gemini_api_error",
                    status_code=resp.status_code,
                    response_body=resp.text[:500],
                )
                raise LLMClientError(
                    detail=f"Google Gemini API error ({resp.status_code}): {resp.text[:200]}",
                    code="GEMINI_API_ERROR",
                    status_code=502,
                )

            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                raise LLMClientError(
                    detail="Google Gemini returned no candidates",
                    code="GEMINI_EMPTY_RESPONSE",
                )

            candidate = candidates[0]
            parts = candidate.get("content", {}).get("parts", [])
            if not parts:
                raise LLMClientError(
                    detail="Google Gemini returned empty candidate content parts",
                    code="GEMINI_EMPTY_PARTS",
                )

            text_content = parts[0].get("text", "").strip()
            parsed_json = self._extract_json(text_content)

            usage = data.get("usageMetadata", {})
            prompt_tokens = usage.get("promptTokenCount")
            completion_tokens = usage.get("candidatesTokenCount")

            return LLMExplanationResult(
                explanation_text=parsed_json.get(
                    "explanation_text", "Anomalous financial transaction detected."
                ),
                risk_assessment=parsed_json.get("risk_assessment", "MEDIUM").upper(),
                recommended_action=parsed_json.get(
                    "recommended_action", "Review transaction details."
                ),
                provider="GEMINI",
                model=self.model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                raw_response=data,
            )

        except httpx.TimeoutException as exc:
            logger.warning("gemini_timeout", timeout=self.timeout_seconds, error=str(exc))
            raise LLMClientError(
                detail=f"Google Gemini API timed out after {self.timeout_seconds}s",
                code="GEMINI_TIMEOUT",
                status_code=504,
            ) from exc
        except httpx.RequestError as exc:
            logger.error("gemini_request_error", error=str(exc))
            raise LLMClientError(
                detail=f"Failed to communicate with Google Gemini API: {exc!s}",
                code="GEMINI_CONNECTION_ERROR",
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

        # Fallback if raw text wasn't strict JSON
        return {
            "explanation_text": text[:300],
            "risk_assessment": "MEDIUM",
            "recommended_action": "Review transaction details.",
        }

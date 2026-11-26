from __future__ import annotations

import json
import os
import re
from typing import Any

from src.core.errors import LLMClientError
from src.core.llm.base import BaseLLMClient, LLMExplanationResult
from src.core.logging import get_logger

logger = get_logger(__name__)


class TensorZeroClient(BaseLLMClient):
    """Client utilizing the high-performance Rust TensorZero Gateway.

    Provides multi-provider fallback routing (e.g. Groq -> Google Gemini)
    and strict structured inference with zero downtime.
    """

    def __init__(
        self,
        config_file: str = "config/tensorzero.toml",
        function_name: str = "explain_anomaly",
        timeout_seconds: float = 15.0,
        google_api_key: str | None = None,
        groq_api_key: str | None = None,
    ) -> None:
        self.config_file = config_file
        self.function_name = function_name
        self.timeout_seconds = timeout_seconds
        self._gateway = None

        from src.config import get_settings

        settings = get_settings()

        # Synchronize environment variables required by TensorZero's Rust core
        g_key = (
            google_api_key
            or getattr(settings, "GOOGLE_AI_STUDIO_API_KEY", None)
            or getattr(settings, "GEMINI_API_KEY", None)
            or os.environ.get("GOOGLE_AI_STUDIO_API_KEY")
            or os.environ.get("GEMINI_API_KEY")
        )
        if g_key:
            os.environ["GOOGLE_AI_STUDIO_API_KEY"] = str(g_key)

        gr_key = (
            groq_api_key
            or getattr(settings, "GROQ_API_KEY", None)
            or os.environ.get("GROQ_API_KEY")
        )
        if gr_key:
            os.environ["GROQ_API_KEY"] = str(gr_key)
        else:
            os.environ["GROQ_API_KEY"] = "gsk_inactive_dummy"

    def get_provider_name(self) -> str:
        return "TENSORZERO"

    def _get_gateway(self):
        """Lazily initialize embedded TensorZero gateway instance."""
        if self._gateway is None:
            try:
                from tensorzero import TensorZeroGateway

                self._gateway = TensorZeroGateway.build_embedded(
                    config_file=self.config_file,
                    timeout=self.timeout_seconds,
                )
                logger.info("tensorzero_gateway_initialized", config_file=self.config_file)
            except Exception as exc:
                logger.error("tensorzero_initialization_failed", error=str(exc))
                raise LLMClientError(
                    detail=f"Failed to initialize TensorZero gateway: {exc}",
                    code="TENSORZERO_INIT_ERROR",
                    status_code=502,
                ) from exc
        return self._gateway

    async def generate_explanation(
        self,
        prompt: str,
        context: dict[str, Any] | None = None,
    ) -> LLMExplanationResult:
        """Executes inference via the TensorZero gateway with automated fallback routing."""
        import asyncio

        gateway = self._get_gateway()

        try:
            # Run embedded synchronous inference in a worker thread to avoid blocking asyncio event loop
            response = await asyncio.to_thread(
                gateway.inference,
                function_name=self.function_name,
                input={
                    "messages": [
                        {"role": "user", "content": prompt},
                    ]
                },
            )

            # Extract generated text from content blocks
            raw_text = ""
            for block in getattr(response, "content", []):
                if getattr(block, "type", "") == "text":
                    raw_text += getattr(block, "text", "")

            parsed = self._extract_json(raw_text)

            # Extract token usage from TensorZero telemetry
            usage = getattr(response, "usage", None)
            prompt_tokens = getattr(usage, "input_tokens", None) if usage else None
            completion_tokens = getattr(usage, "output_tokens", None) if usage else None
            variant_used = getattr(response, "variant_name", "tensorzero-gateway")

            # Defensively extract structured fields whether flat, analysis_report, or investigation_summary
            report = parsed.get("analysis_report") or parsed.get("investigation_summary") or {}

            explanation_text = parsed.get("explanation_text")
            if not explanation_text and report:
                findings = report.get("findings") or report.get("investigative_conclusions") or {}
                explanation_text = (
                    findings.get("summary")
                    or findings.get("analysis")
                    or str(report)
                )
            if not explanation_text:
                explanation_text = raw_text.strip() or "Anomalous financial transaction detected."

            risk_assessment = parsed.get("risk_assessment")
            if isinstance(risk_assessment, dict):
                risk_assessment = (
                    risk_assessment.get("overall_risk_level")
                    or risk_assessment.get("level")
                    or "HIGH"
                )
            elif not risk_assessment and report:
                risk_info = report.get("risk_assessment", {})
                if isinstance(risk_info, dict):
                    risk_assessment = (
                        risk_info.get("overall_risk_level")
                        or risk_info.get("level")
                        or ("CRITICAL" if float(risk_info.get("overall_risk_score", 0)) > 0.8 else "HIGH")
                    )
                else:
                    risk_assessment = str(risk_info)
            if not risk_assessment:
                risk_assessment = "HIGH"

            recommended_action = parsed.get("recommended_action")
            if isinstance(recommended_action, list):
                if recommended_action and isinstance(recommended_action[0], dict):
                    recommended_action = (
                        recommended_action[0].get("action")
                        or recommended_action[0].get("recommendation")
                    )
                elif recommended_action and isinstance(recommended_action[0], str):
                    recommended_action = recommended_action[0]
            elif not recommended_action and report:
                findings = report.get("investigative_conclusions") or {}
                recs = findings.get("recommended_actions") or report.get("recommendations") or []
                if recs and isinstance(recs, list):
                    if isinstance(recs[0], dict):
                        recommended_action = recs[0].get("action") or recs[0].get("recommendation")
                    elif isinstance(recs[0], str):
                        recommended_action = recs[0]
            if not recommended_action:
                recommended_action = "Hold transaction and review with compliance."

            return LLMExplanationResult(
                explanation_text=str(explanation_text),
                risk_assessment=str(risk_assessment).upper(),
                recommended_action=str(recommended_action),
                provider="TENSORZERO",
                model=f"tensorzero/{variant_used}",
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                raw_response={
                    "inference_id": str(getattr(response, "inference_id", "")),
                    "episode_id": str(getattr(response, "episode_id", "")),
                    "variant_name": variant_used,
                },
            )

        except Exception as exc:
            logger.error("tensorzero_inference_failed", error=str(exc))
            raise LLMClientError(
                detail=f"TensorZero gateway inference error: {exc}",
                code="TENSORZERO_INFERENCE_ERROR",
                status_code=502,
            ) from exc

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any]:
        """Safely parses JSON from model output, stripping markdown formatting."""
        cleaned = text.strip()
        if "```json" in cleaned:
            match = re.search(r"```json\s*(.*?)\s*```", cleaned, re.DOTALL)
            if match:
                cleaned = match.group(1).strip()
        elif "```" in cleaned:
            match = re.search(r"```\s*(.*?)\s*```", cleaned, re.DOTALL)
            if match:
                cleaned = match.group(1).strip()

        try:
            return json.loads(cleaned)
        except Exception:
            # Fallback: search for first { and last }
            first_brace = cleaned.find("{")
            last_brace = cleaned.rfind("}")
            if first_brace != -1 and last_brace != -1:
                try:
                    return json.loads(cleaned[first_brace : last_brace + 1])
                except Exception:
                    pass
            return {"explanation_text": cleaned}

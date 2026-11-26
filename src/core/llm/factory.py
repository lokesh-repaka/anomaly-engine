from __future__ import annotations

from typing import TYPE_CHECKING

from src.config import get_settings
from src.core.llm.base import BaseLLMClient
from src.core.llm.gemini import GeminiClient
from src.core.llm.groq import GroqClient
from src.core.llm.mock import MockLLMClient
from src.core.llm.openai import OpenAIClient
from src.core.logging import get_logger

if TYPE_CHECKING:
    from src.config import Settings

logger = get_logger(__name__)


def get_llm_client(settings: Settings | None = None) -> BaseLLMClient:
    """Factory function returning the configured LLM client provider.

    Defaults to MockLLMClient if API keys are not supplied or provider is MOCK.
    """
    app_settings = settings or get_settings()
    provider = app_settings.LLM_PROVIDER.upper()

    if provider == "GROQ":
        groq_key = getattr(app_settings, "GROQ_API_KEY", None) or app_settings.JEV_API_KEY
        if groq_key:
            logger.info("llm_client_initialized", provider="GROQ", model=app_settings.LLM_MODEL)
            return GroqClient(
                api_key=groq_key,
                model=app_settings.LLM_MODEL or "openai/gpt-oss-120b",
                timeout_seconds=app_settings.LLM_TIMEOUT_SECONDS,
            )
        logger.warning("groq_api_key_missing_fallback_to_mock")
        return MockLLMClient()

    if provider == "GEMINI":
        if app_settings.GEMINI_API_KEY:
            logger.info("llm_client_initialized", provider="GEMINI", model=app_settings.LLM_MODEL)
            return GeminiClient(
                api_key=app_settings.GEMINI_API_KEY,
                model=app_settings.LLM_MODEL,
                timeout_seconds=app_settings.LLM_TIMEOUT_SECONDS,
            )
        logger.warning("gemini_api_key_missing_fallback_to_mock")
        return MockLLMClient()

    if provider == "OPENAI":
        if app_settings.OPENAI_API_KEY:
            logger.info("llm_client_initialized", provider="OPENAI", model=app_settings.LLM_MODEL)
            return OpenAIClient(
                api_key=app_settings.OPENAI_API_KEY,
                model=app_settings.LLM_MODEL,
                timeout_seconds=app_settings.LLM_TIMEOUT_SECONDS,
            )
        logger.warning("openai_api_key_missing_fallback_to_mock")
        return MockLLMClient()

    if provider == "TENSORZERO":
        from src.core.llm.tensorzero import TensorZeroClient

        config_path = getattr(app_settings, "TENSORZERO_CONFIG_FILE", "config/tensorzero.toml")
        logger.info("llm_client_initialized", provider="TENSORZERO", config_file=config_path)
        return TensorZeroClient(
            config_file=config_path,
            timeout_seconds=app_settings.LLM_TIMEOUT_SECONDS,
        )

    return MockLLMClient()

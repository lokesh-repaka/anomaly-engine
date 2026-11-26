from __future__ import annotations

import os
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from src.config import Settings, get_settings
from src.core.auth import AuthenticatedUser, require_roles
from src.core.constants import UserRole

router = APIRouter(prefix="/ai", tags=["AI Configuration"])

AVAILABLE_PROVIDERS: list[dict[str, Any]] = [
    {
        "id": "LAYA",
        "name": "Laya (Open-Source)",
        "description": "421M non-autoregressive System-1 decision model by ConvAI Innovations (100% Free, runs locally on your Mac)",
        "models": [
            "laya-421m-decision",
            "laya-multilingual-base",
        ],
        "default_model": "laya-421m-decision",
        "key_hint": "No API Key required (100% Local / Free)",
    },
    {
        "id": "GROQ",
        "name": "Groq (Ultra-Fast LPU)",
        "description": "Sub-150ms inference on open weights (Recommended for explanations & audit)",
        "models": [
            "llama-3.3-70b-versatile",
            "llama-3.1-8b-instant",
            "mixtral-8x7b-32768",
            "gemma2-9b-it",
        ],
        "default_model": "llama-3.3-70b-versatile",
        "key_hint": "Starts with gsk_...",
    },
    {
        "id": "GEMINI",
        "name": "Google Gemini",
        "description": "Multimodal reasoning and incident narratives via Google AI Studio",
        "models": [
            "gemini-1.5-flash",
            "gemini-1.5-pro",
            "gemini-2.0-flash",
        ],
        "default_model": "gemini-1.5-flash",
        "key_hint": "Google AI Studio API Key",
    },
    {
        "id": "JEV",
        "name": "TypeSafe Jev",
        "description": "Structured decision model for semantic classification (Runs when Jev API key is provided)",
        "models": [
            "jev-v1-decision",
        ],
        "default_model": "jev-v1-decision",
        "key_hint": "TypeSafe Jev API Key (Starts with ts_...)",
    },
]


class AIConfigUpdateRequest(BaseModel):
    provider: str | None = Field(default=None, description="Selected provider: LAYA, GROQ, GEMINI, or JEV")
    model: str | None = Field(default=None, description="Model identifier")
    api_key: str | None = Field(default=None, description="API Key for the provider")
    decision_engine: str | None = Field(default=None, description="Decision engine toggle: laya or jev")
    jev_api_key: str | None = Field(default=None, description="API Key for Jev")
    enabled: bool = Field(default=True, description="Enable or disable AI tier")


def _mask_key(key: str | None) -> str | None:
    if not key or len(key) < 8:
        return "••••••••" if key else None
    return f"{key[:4]}••••{key[-4:]}"


@router.get(
    "/config",
    summary="Get active AI provider and model configuration",
)
def get_ai_config(
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    """Returns current active AI engine, model, key status, and available options."""
    provider = (settings.LLM_PROVIDER or "GROQ").upper()
    decision_engine = (settings.JEV_ENGINE_TYPE or "laya").lower()

    active_key = None
    if provider == "GROQ":
        active_key = getattr(settings, "GROQ_API_KEY", None)
    elif provider == "GEMINI":
        active_key = settings.GEMINI_API_KEY

    return {
        "provider": provider,
        "model": settings.LLM_MODEL or "llama-3.3-70b-versatile",
        "decision_engine": decision_engine,
        "has_api_key": bool(active_key),
        "masked_api_key": _mask_key(active_key),
        "has_jev_key": bool(settings.JEV_API_KEY),
        "masked_jev_key": _mask_key(settings.JEV_API_KEY),
        "jev_enabled": settings.JEV_ENABLED,
        "available_providers": AVAILABLE_PROVIDERS,
    }


@router.post(
    "/config",
    summary="Update active AI provider, model, and API key",
)
def update_ai_config(
    payload: AIConfigUpdateRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    """Updates runtime AI configuration for both Tier 0 decisions and Tier 4 explanations."""
    # 1. Update Decision Engine (Laya vs Jev)
    if payload.decision_engine:
        de = payload.decision_engine.lower()
        if de in ("jev", "api"):
            settings.JEV_ENABLED = True
            if payload.jev_api_key:
                settings.JEV_API_KEY = payload.jev_api_key
                settings.JEV_ENGINE_TYPE = "api"
            elif payload.api_key and payload.provider == "JEV":
                settings.JEV_API_KEY = payload.api_key
                settings.JEV_ENGINE_TYPE = "api"
            elif settings.JEV_API_KEY:
                settings.JEV_ENGINE_TYPE = "api"
            else:
                settings.JEV_ENGINE_TYPE = "laya"
        else:
            settings.JEV_ENABLED = True
            settings.JEV_ENGINE_TYPE = "laya"

    # 2. Update LLM Provider if supplied
    if payload.provider:
        prov = payload.provider.upper()
        if prov in ("GROQ", "GEMINI"):
            settings.LLM_PROVIDER = prov  # type: ignore[assignment]
            if payload.model:
                settings.LLM_MODEL = payload.model
            if payload.api_key:
                if prov == "GROQ":
                    settings.GROQ_API_KEY = payload.api_key
                elif prov == "GEMINI":
                    settings.GEMINI_API_KEY = payload.api_key
        elif prov == "JEV":
            settings.JEV_ENABLED = True
            if payload.api_key:
                settings.JEV_API_KEY = payload.api_key
                settings.JEV_ENGINE_TYPE = "api"
            elif settings.JEV_API_KEY:
                settings.JEV_ENGINE_TYPE = "api"
            else:
                settings.JEV_ENGINE_TYPE = "laya"
        elif prov == "LAYA":
            settings.JEV_ENABLED = True
            settings.JEV_ENGINE_TYPE = "laya"


    # Optionally persist to .env if in local development
    env_path = os.path.join(os.getcwd(), ".env")
    if os.path.exists(env_path):
        try:
            with open(env_path, "r") as f:
                lines = f.readlines()
            
            new_lines = []
            key_name = f"{prov}_API_KEY"
            found_key = False
            for line in lines:
                if payload.api_key and (line.startswith(f"{key_name}=") or (prov == "GROQ" and line.startswith("GROQ_API_KEY="))):
                    new_lines.append(f"{key_name}={payload.api_key}\n")
                    found_key = True
                elif line.startswith("LLM_PROVIDER="):
                    new_lines.append(f"LLM_PROVIDER={prov}\n")
                elif line.startswith("LLM_MODEL="):
                    new_lines.append(f"LLM_MODEL={payload.model}\n")
                elif line.startswith("JEV_ENGINE_TYPE="):
                    new_lines.append(f"JEV_ENGINE_TYPE={settings.JEV_ENGINE_TYPE}\n")
                else:
                    new_lines.append(line)
            
            if payload.api_key and not found_key:
                new_lines.append(f"{key_name}={payload.api_key}\n")

            with open(env_path, "w") as f:
                f.writelines(new_lines)
        except Exception:
            pass

    return get_ai_config(settings)


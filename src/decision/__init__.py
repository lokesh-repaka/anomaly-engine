from __future__ import annotations

from typing import TYPE_CHECKING

from src.decision.base import BaseDecisionEngine
from src.decision.jev_engine import JevDecisionEngine
from src.decision.laya_engine import LayaDecisionEngine
from src.decision.mock_engine import MockDecisionEngine
from src.decision.schemas import DecisionAction, DecisionResult

if TYPE_CHECKING:
    from src.config import Settings


def get_decision_engine(settings: Settings | None = None) -> BaseDecisionEngine:
    """Returns the active decision engine based on runtime settings.

    - Default: LayaDecisionEngine (Open-source System-1 model by ConvAI Innovations)
    - If user provided JEV_API_KEY and selected Jev: JevDecisionEngine (Live TypeSafe API)
    - If explicitly set to 'mock': MockDecisionEngine
    """
    if settings is None:
        from src.config import get_settings

        settings = get_settings()

    engine_type = (getattr(settings, "JEV_ENGINE_TYPE", "laya") or "laya").lower()

    # If user selected Jev AND provided an API key, use live TypeSafe Jev
    if engine_type in ("jev", "api") and getattr(settings, "JEV_API_KEY", None):
        return JevDecisionEngine(
            api_key=settings.JEV_API_KEY,
            api_url=getattr(settings, "JEV_API_URL", "https://api.typesafe.ai"),
            model_path=getattr(settings, "JEV_MODEL_PATH", None),
            confidence_threshold=getattr(settings, "JEV_CONFIDENCE_THRESHOLD", 0.85),
            timeout_seconds=getattr(settings, "JEV_TIMEOUT_SECONDS", 3.0),
        )

    if engine_type == "mock":
        return MockDecisionEngine(
            confidence_threshold=getattr(settings, "JEV_CONFIDENCE_THRESHOLD", 0.85)
        )

    # Default to open-source Laya
    return LayaDecisionEngine(
        confidence_threshold=getattr(settings, "JEV_CONFIDENCE_THRESHOLD", 0.85),
        lazy_load=getattr(settings, "LAYA_LAZY_LOAD", True),
    )


__all__ = [
    "BaseDecisionEngine",
    "DecisionAction",
    "DecisionResult",
    "JevDecisionEngine",
    "LayaDecisionEngine",
    "MockDecisionEngine",
    "get_decision_engine",
]

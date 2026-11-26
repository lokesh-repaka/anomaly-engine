from __future__ import annotations

from enum import StrEnum
from pydantic import BaseModel, Field


class DecisionAction(StrEnum):
    APPROVE = "APPROVE"  # Confident normal, can fast-pass
    FLAG = "FLAG"        # Confident anomaly, flag immediately
    PASS_TO_PIPELINE = "PASS_TO_PIPELINE"  # Uncertain or standard transaction, send through Tiers 1-4


class DecisionResult(BaseModel):
    action: DecisionAction
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str | None = None
    model_name: str
    latency_ms: float = 0.0

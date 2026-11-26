from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ExplanationRequest(BaseModel):
    """Payload to trigger explanation generation for an anomaly."""

    force_regenerate: bool = Field(
        default=False,
        description="If True, bypasses in-memory and database caches and re-invokes the LLM.",
    )


class ExplanationResponse(BaseModel):
    """Structured response containing executive explanation, risk level, and recommended actions."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    anomaly_id: uuid.UUID
    explanation_text: str = Field(
        ...,
        description="Executive explanation of why the transaction was flagged anomalous.",
    )
    risk_assessment: str = Field(
        ...,
        description="Calibrated risk assessment rating (CRITICAL, HIGH, MEDIUM, LOW).",
    )
    recommended_action: str = Field(
        ...,
        description="Concrete operational instruction for the compliance reviewer.",
    )
    provider: str = Field(
        ...,
        description="LLM provider that generated or served the explanation (GEMINI, OPENAI, MOCK).",
    )
    model: str = Field(
        ...,
        description="Specific model identifier used (e.g., gemini-1.5-flash, gpt-4o-mini).",
    )
    cached: bool = Field(
        default=False,
        description="Indicates whether this explanation was served from cache or newly generated.",
    )
    cache_key: str = Field(
        ...,
        description="Deterministic SHA-256 pattern hash used for caching and deduplication.",
    )
    prompt_tokens: int | None = Field(
        default=None,
        description="Number of prompt/input tokens consumed.",
    )
    completion_tokens: int | None = Field(
        default=None,
        description="Number of completion/output tokens generated.",
    )
    estimated_cost_usd: float | None = Field(
        default=None,
        description="Estimated LLM API cost in USD for this explanation.",
    )
    generation_duration_ms: float | None = Field(
        default=None,
        description="Total duration in milliseconds spent invoking the LLM provider.",
    )
    created_at: datetime
    updated_at: datetime

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.core.constants import RuleType, Severity


class ZScoreRuleParameters(BaseModel):
    """Configuration parameters for Tier 2 statistical Z-score outlier detection."""

    threshold: float = Field(
        default=3.0,
        ge=0.5,
        description="Number of standard deviations from historical mean to flag as outlier",
        examples=[3.0],
    )
    min_samples: int = Field(
        default=5,
        ge=3,
        description="Minimum historical transactions required before evaluating z-score",
        examples=[5],
    )
    window_days: int | None = Field(
        default=30,
        ge=1,
        description="Sliding historical lookback window in days (None for all history)",
        examples=[30],
    )
    category_specific: bool = Field(
        default=False,
        description="Whether to isolate historical distribution by transaction category",
        examples=[False],
    )


class RuleCreate(BaseModel):
    """Schema for registering a new anomaly detection rule."""

    name: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description="Unique descriptive name for the rule",
        examples=["High Value Software Spend"],
    )
    description: str | None = Field(
        default=None,
        description="Optional human explanation of what the rule targets",
    )
    rule_type: RuleType = Field(
        ...,
        description="Rule classification: THRESHOLD, DUPLICATE, FREQUENCY, or STATISTICAL",
    )
    severity: Severity = Field(
        ...,
        description="Default anomaly severity: LOW, MEDIUM, HIGH, or CRITICAL",
    )
    parameters: dict[str, Any] = Field(
        ...,
        description="Rule configuration parameters (typed per rule_type)",
        examples=[{"max_amount": 10000.00, "category": "SOFTWARE"}],
    )
    is_active: bool = Field(
        default=True,
        description="Whether the rule is immediately active upon creation",
    )


class RuleStatusUpdate(BaseModel):
    """Schema for toggling a rule's active state."""

    is_active: bool = Field(
        ...,
        description="Target active state for the rule",
    )


class RuleResponse(BaseModel):
    """Full representation of a configured detection rule."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None = None
    rule_type: str
    severity: str
    parameters: dict[str, Any]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class RuleStatsResponse(BaseModel):
    """Effectiveness and precision metrics for a specific detection rule."""

    rule_id: uuid.UUID
    rule_name: str
    total_triggered: int
    confirmed_count: int
    dismissed_count: int
    open_count: int
    precision_rate: float

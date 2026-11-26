from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.core.constants import FeedbackDecision
from src.schemas.explanation import ExplanationResponse
from src.schemas.rule import RuleResponse
from src.schemas.transaction import TransactionResponse


class AnomalyListItem(BaseModel):
    """Summary item displayed in the analyst triage queue."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    transaction_id: uuid.UUID
    account_id: str
    severity: str
    status: str
    detection_method: str = "RULE"
    rule_id: uuid.UUID | None = None
    rule_name: str | None = None
    transaction_amount: Decimal | None = None
    detected_at: datetime


class AnomalyFeedbackResponse(BaseModel):
    """Feedback decision record attached to an anomaly."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    decision: str
    reviewer: str
    notes: str | None = None
    created_at: datetime


class AnomalyDetailResponse(BaseModel):
    """Full anomaly context including triggering transaction, rule, and feedback history."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    transaction_id: uuid.UUID
    rule_id: uuid.UUID | None = None
    account_id: str
    severity: str
    detection_method: str
    status: str
    details: dict[str, Any]
    detected_at: datetime
    updated_at: datetime
    transaction: TransactionResponse | None = None
    rule: RuleResponse | None = None
    feedback: list[AnomalyFeedbackResponse] = Field(default_factory=list)
    explanation: ExplanationResponse | None = None
    amount: Decimal | None = None
    currency: str | None = None
    rule_name: str | None = None

    @model_validator(mode="after")
    def populate_convenience_fields(self) -> "AnomalyDetailResponse":
        if self.transaction is not None:
            if self.amount is None:
                self.amount = self.transaction.amount
            if self.currency is None:
                self.currency = self.transaction.currency
        if self.rule is not None and not self.rule_name:
            self.rule_name = self.rule.name
        return self


class AnomalyTriageRequest(BaseModel):
    """Request payload submitted by a human reviewer to triage an anomaly."""

    decision: FeedbackDecision | None = Field(
        default=None,
        description="Reviewer judgment: CONFIRMED or DISMISSED",
        examples=["CONFIRMED"],
    )
    status: FeedbackDecision | None = Field(
        default=None,
        description="Reviewer judgment alias: CONFIRMED or DISMISSED",
        examples=["CONFIRMED"],
    )
    reviewer: str = Field(
        default="system_user",
        min_length=1,
        max_length=64,
        description="Identifier of analyst submitting triage decision",
        examples=["john_auditor"],
    )
    notes: str | None = Field(
        default=None,
        max_length=2000,
        description="Optional justification or context for the decision",
        examples=["Verified with finance department. Legitimate anomalous expense."],
    )

    @model_validator(mode="after")
    def resolve_decision(self) -> "AnomalyTriageRequest":
        if self.decision is None and self.status is not None:
            self.decision = self.status
        elif self.status is None and self.decision is not None:
            self.status = self.decision
        if self.decision is None:
            raise ValueError("Either 'decision' or 'status' must be provided (CONFIRMED or DISMISSED)")
        return self


class AnomalyTriageResponse(BaseModel):
    """Response returned upon successfully triaging an anomaly."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    updated_at: datetime
    feedback: AnomalyFeedbackResponse

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BatchReevaluationRequest(BaseModel):
    """Request payload for historical batch re-evaluation (FR-802)."""

    model_config = ConfigDict(from_attributes=True)

    date_from: datetime | None = Field(
        default=None,
        description="Start of historical window. If omitted, computed from lookback_days.",
    )
    date_to: datetime | None = Field(
        default=None,
        description="End of historical window. Defaults to current timestamp if omitted.",
    )
    rule_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Subset of rule IDs to evaluate. If omitted, all active rules are evaluated.",
    )
    contract_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Subset of contract IDs to evaluate. If omitted, all contracts evaluated.",
    )
    lookback_days: int | None = Field(
        default=None,
        ge=1,
        le=365,
        description="Convenience lookback window in days (used if date_from is omitted).",
    )
    dry_run: bool = Field(
        default=False,
        description="If True, simulates evaluation without persisting new anomalies.",
    )
    limit: int = Field(
        default=1000,
        ge=1,
        le=10000,
        description="Maximum number of historical transactions to scan in this batch run.",
    )


class SingleRuleReevaluationRequest(BaseModel):
    """Request payload for targeted single-rule historical re-evaluation."""

    model_config = ConfigDict(from_attributes=True)

    lookback_days: int = Field(
        default=30,
        ge=1,
        le=365,
        description="Number of days in the past to re-evaluate transactions for.",
    )
    dry_run: bool = Field(
        default=False,
        description="If True, simulates evaluation without persisting new anomalies.",
    )
    limit: int = Field(
        default=1000,
        ge=1,
        le=10000,
        description="Maximum number of historical transactions to evaluate.",
    )


class BatchReevaluationResponse(BaseModel):
    """Operational summary of batch re-evaluation execution."""

    model_config = ConfigDict(from_attributes=True)

    transactions_scanned: int
    anomalies_flagged: int
    anomalies_persisted: int
    duplicates_skipped: int
    dry_run: bool
    duration_ms: float
    new_anomaly_ids: list[uuid.UUID]
    rule_ids_evaluated: list[uuid.UUID]

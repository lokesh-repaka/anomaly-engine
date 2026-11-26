from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.features import TransactionFeatureVector


class TransactionCreate(BaseModel):
    """Schema for ingesting a new financial transaction."""

    model_config = ConfigDict(extra="ignore")

    transaction_ref: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Client unique transaction reference",
        examples=["TXN-90210-A"],
    )
    account_id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Originating account / customer ID",
        examples=["ACC-7890"],
    )
    amount: Decimal = Field(
        ...,
        gt=0,
        description="Monetary transaction amount (must be positive)",
        examples=[15420.50],
    )
    currency: str = Field(
        default="USD",
        min_length=3,
        max_length=3,
        description="ISO-4217 3-letter currency code",
        examples=["USD"],
    )
    category: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Spending category identifier",
        examples=["SOFTWARE"],
    )
    merchant_name: str | None = Field(
        default=None,
        max_length=128,
        description="Merchant or vendor name",
        examples=["CloudHosting Inc"],
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Custom extensible attributes dictionary",
    )
    occurred_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Real-world transaction timestamp (ISO-8601)",
        examples=["2026-09-16T12:00:00Z"],
    )


class TransactionAnomalySummary(BaseModel):
    """Compact anomaly information returned within transaction ingestion responses."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_id: uuid.UUID | None = None
    rule_name: str | None = None
    severity: str
    detection_method: str = "RULE"
    status: str = "OPEN"
    details: dict[str, Any] = Field(default_factory=dict)
    ai_explanation: str | None = None
    recommended_action: str | None = None


class TransactionResponse(BaseModel):
    """Detailed response returned after transaction creation or retrieval."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    tenant_id: str = "default-tenant"
    transaction_ref: str
    account_id: str
    amount: Decimal
    currency: str
    category: str
    merchant_name: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict, validation_alias="metadata_dict")
    occurred_at: datetime
    anomalies_detected: int = 0
    anomalies: list[TransactionAnomalySummary] = Field(default_factory=list)
    features: TransactionFeatureVector | None = None
    created_at: datetime


class TransactionListItem(BaseModel):
    """Compact summary item returned in transaction collection queries."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    transaction_ref: str
    account_id: str
    amount: Decimal
    currency: str
    category: str
    occurred_at: datetime
    anomaly_count: int = 0


class TransactionBatchRequest(BaseModel):
    """Batch ingestion request containing an array of up to 500 transactions."""

    transactions: list[TransactionCreate] = Field(
        ...,
        min_length=1,
        max_length=500,
        description="List of transactions to ingest",
    )


class TransactionBatchResponse(BaseModel):
    """Summary of batch ingestion processing."""

    total: int
    inserted: int
    anomalies_detected: int
    items: list[TransactionResponse]


class CSVUploadRowError(BaseModel):
    """Details of an individual row validation failure during CSV upload."""

    row: int
    transaction_ref: str | None = None
    reason: str


class CSVUploadSummaryResponse(BaseModel):
    """Response returned after processing a CSV bulk upload file."""

    total_rows_processed: int
    successful_inserts: int
    skipped_duplicates: int
    failed_rows: int
    anomalies_detected: int
    processing_time_ms: float
    errors: list[CSVUploadRowError] = Field(default_factory=list)

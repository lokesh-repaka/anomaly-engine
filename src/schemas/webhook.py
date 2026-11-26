from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class WebhookCreate(BaseModel):
    """Payload for registering a new webhook subscription."""

    url: HttpUrl = Field(
        ...,
        description="Target destination endpoint URL (must use HTTP or HTTPS).",
        examples=["https://api.example.com/webhooks/anomalies"],
    )
    secret: str | None = Field(
        default=None,
        min_length=8,
        max_length=128,
        description="Shared secret for HMAC-SHA256 signatures. Auto-generated if omitted.",
    )
    description: str | None = Field(
        default=None,
        max_length=255,
        description="Optional human-readable description for compliance and routing.",
        examples=["Slack alerting bot for critical risk anomalies"],
    )
    event_types: list[str] = Field(
        default=["anomaly.critical"],
        description="List of event types subscribed to (e.g. 'anomaly.critical', '*').",
    )

    @field_validator("url", mode="after")
    @classmethod
    def validate_url_scheme(cls, v: HttpUrl) -> HttpUrl:
        if v.scheme not in ("http", "https"):
            raise ValueError("Webhook URL must use http or https scheme")
        return v


class WebhookUpdate(BaseModel):
    """Payload for updating webhook subscription details."""

    is_active: bool | None = Field(default=None, description="Toggle subscription active state.")
    description: str | None = Field(default=None, max_length=255)
    event_types: list[str] | None = Field(default=None)


class WebhookResponse(BaseModel):
    """Public representation of a webhook subscription."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    url: str
    description: str | None = None
    event_types: list[str]
    is_active: bool
    failure_count: int
    last_delivery_at: datetime | None = None
    last_delivery_status: int | None = None
    created_at: datetime
    updated_at: datetime


class WebhookTestResponse(BaseModel):
    """Result of a test ping dispatch to a webhook endpoint."""

    model_config = ConfigDict(from_attributes=True)

    success: bool
    status_code: int | None
    duration_ms: float
    message: str

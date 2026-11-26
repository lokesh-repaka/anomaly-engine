from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="Unique asynchronous job identifier")
    tenant_id: str = Field(..., description="Scoped tenant identifier")
    job_type: str = Field(..., description="Type of async workload")
    status: str = Field(
        ...,
        description="Current job status (PENDING, PROCESSING, COMPLETED, FAILED)",
    )
    progress_pct: int = Field(..., ge=0, le=100, description="Completion percentage (0-100)")
    result_summary: dict[str, Any] = Field(
        default_factory=dict,
        description="Execution metrics or summary",
    )
    error_message: str | None = Field(default=None, description="Failure details if job FAILED")
    created_at: datetime = Field(..., description="Job dispatch timestamp")
    updated_at: datetime = Field(..., description="Last progress update timestamp")
    completed_at: datetime | None = Field(
        default=None,
        description="Job completion or termination timestamp",
    )

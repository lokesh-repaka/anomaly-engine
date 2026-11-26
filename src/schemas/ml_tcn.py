from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class TCNTrainingRequest(BaseModel):
    seq_len: int = Field(10, ge=3, le=50, description="Rolling sequence length per account")
    min_accounts: int = Field(5, ge=2, description="Minimum accounts with sequence history")
    epochs: int = Field(35, ge=5, le=200, description="Training epochs")
    learning_rate: float = Field(0.002, gt=0, le=0.1, description="Learning rate")
    dry_run: bool = Field(False, description="Dry run without persisting model")


class TCNTrainingResponse(BaseModel):
    model_version: str
    seq_len: int
    accounts_trained: int
    sequences_count: int
    final_loss: float
    accuracy: float
    trained_at: datetime
    message: str


class TCNModelInfo(BaseModel):
    model_version: str
    is_trained: bool
    seq_len: int | None = None
    accounts_trained: int | None = None
    sequences_count: int | None = None
    metrics: dict[str, float] | None = None
    last_trained_at: datetime | None = None

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

FEATURE_NAMES: tuple[str, ...] = (
    "account_avg_amount_30d",
    "account_std_amount_30d",
    "account_txn_count_7d",
    "account_txn_count_24h",
    "amount_to_avg_ratio",
    "time_since_last_txn_hours",
    "is_new_vendor",
    "hour_of_day",
    "day_of_week",
    "amount_log",
)


class TransactionFeatureVector(BaseModel):
    """Normalized 10-feature derived representation of a transaction for ML inference and training.

    Complies with FR-901 (Feature Engineering Pipeline).
    """

    model_config = ConfigDict(from_attributes=True)

    account_avg_amount_30d: float = Field(
        default=0.0,
        description="Average transaction amount for this account over past 30 days",
    )
    account_std_amount_30d: float = Field(
        default=0.0,
        description="Sample standard deviation of amounts for this account over past 30 days",
    )
    account_txn_count_7d: int = Field(
        default=0,
        ge=0,
        description="Number of transactions for this account in past 7 days",
    )
    account_txn_count_24h: int = Field(
        default=0,
        ge=0,
        description="Number of transactions for this account in past 24 hours",
    )
    amount_to_avg_ratio: float = Field(
        default=1.0,
        ge=0.0,
        description="Ratio of current amount to account's 30-day average (1.0 if no prior history)",
    )
    time_since_last_txn_hours: float = Field(
        default=720.0,
        ge=0.0,
        description="Hours elapsed since previous transaction (default 720.0h if first txn)",
    )
    is_new_vendor: int = Field(
        default=1,
        ge=0,
        le=1,
        description="1 if vendor has never been seen before for this account, else 0",
    )
    hour_of_day: int = Field(
        ...,
        ge=0,
        le=23,
        description="Hour of day extracted from transaction timestamp (0–23)",
    )
    day_of_week: int = Field(
        ...,
        ge=0,
        le=6,
        description="Day of week extracted from transaction timestamp (0=Monday, 6=Sunday)",
    )
    amount_log: float = Field(
        ...,
        description="Natural log of monetary amount ln(amount + 1.0) to reduce positive skew",
    )

    def to_array(self) -> list[float]:
        """Exports ordered 10-dimensional numerical vector for ML model input."""
        return [
            float(self.account_avg_amount_30d),
            float(self.account_std_amount_30d),
            float(self.account_txn_count_7d),
            float(self.account_txn_count_24h),
            float(self.amount_to_avg_ratio),
            float(self.time_since_last_txn_hours),
            float(self.is_new_vendor),
            float(self.hour_of_day),
            float(self.day_of_week),
            float(self.amount_log),
        ]

    def to_list(self) -> list[float]:
        """Alias for to_array()."""
        return self.to_array()

    def to_dict(self) -> dict[str, Any]:
        """Exports structured dictionary representation of the feature vector."""
        return self.model_dump()

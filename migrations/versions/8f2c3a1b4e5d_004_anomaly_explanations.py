"""004_anomaly_explanations

Revision ID: 8f2c3a1b4e5d
Revises: 73bce6314cf0
Create Date: 2026-09-17 17:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8f2c3a1b4e5d"
down_revision: str | Sequence[str] | None = "73bce6314cf0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema to add anomaly_explanations table."""
    op.create_table(
        "anomaly_explanations",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("anomaly_id", sa.Uuid(), nullable=False),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("explanation_text", sa.Text(), nullable=False),
        sa.Column("risk_assessment", sa.String(length=32), nullable=False),
        sa.Column("recommended_action", sa.Text(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=True),
        sa.Column("generation_duration_ms", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["anomaly_id"], ["anomalies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("anomaly_id", name="uq_anomaly_explanations_anomaly_id"),
    )
    op.create_index(
        op.f("ix_anomaly_explanations_anomaly_id"),
        "anomaly_explanations",
        ["anomaly_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_anomaly_explanations_cache_key"),
        "anomaly_explanations",
        ["cache_key"],
        unique=False,
    )
    op.create_index(
        op.f("ix_anomaly_explanations_created_at"),
        "anomaly_explanations",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema to drop anomaly_explanations table."""
    op.drop_index(op.f("ix_anomaly_explanations_created_at"), table_name="anomaly_explanations")
    op.drop_index(op.f("ix_anomaly_explanations_cache_key"), table_name="anomaly_explanations")
    op.drop_index(op.f("ix_anomaly_explanations_anomaly_id"), table_name="anomaly_explanations")
    op.drop_table("anomaly_explanations")

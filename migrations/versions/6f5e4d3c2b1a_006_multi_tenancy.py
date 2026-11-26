"""006_multi_tenancy

Revision ID: 6f5e4d3c2b1a
Revises: 5e4d3c2b1a0f
Create Date: 2026-09-17 19:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6f5e4d3c2b1a"
down_revision: str | Sequence[str] | None = "5e4d3c2b1a0f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema to partition models across tenants."""
    # 1. Transactions
    op.add_column(
        "transactions",
        sa.Column(
            "tenant_id",
            sa.String(length=64),
            server_default="default-tenant",
            nullable=False,
        ),
    )
    op.drop_constraint("uq_transactions_ref", "transactions", type_="unique")
    op.create_unique_constraint(
        "uq_transactions_tenant_ref",
        "transactions",
        ["tenant_id", "transaction_ref"],
    )
    op.create_index(
        "ix_transactions_tenant_occurred",
        "transactions",
        ["tenant_id", sa.text("occurred_at DESC")],
    )
    op.create_index(
        "ix_transactions_tenant_account",
        "transactions",
        ["tenant_id", "account_id"],
    )

    # 2. Rules
    op.add_column(
        "rules",
        sa.Column(
            "tenant_id",
            sa.String(length=64),
            server_default="default-tenant",
            nullable=False,
        ),
    )
    op.drop_constraint("uq_rules_name", "rules", type_="unique")
    op.create_unique_constraint(
        "uq_rules_tenant_name",
        "rules",
        ["tenant_id", "name"],
    )
    op.create_index(
        "ix_rules_tenant_active",
        "rules",
        ["tenant_id", "rule_type", "is_active"],
    )

    # 3. Anomalies
    op.add_column(
        "anomalies",
        sa.Column(
            "tenant_id",
            sa.String(length=64),
            server_default="default-tenant",
            nullable=False,
        ),
    )
    op.create_index(
        "ix_anomalies_tenant_status",
        "anomalies",
        ["tenant_id", "status", sa.text("detected_at DESC")],
    )
    op.create_index(
        "ix_anomalies_tenant_detected",
        "anomalies",
        ["tenant_id", sa.text("detected_at DESC")],
    )

    # 4. Contracts
    op.add_column(
        "contracts",
        sa.Column(
            "tenant_id",
            sa.String(length=64),
            server_default="default-tenant",
            nullable=False,
        ),
    )
    op.create_index(
        "ix_contracts_tenant_vendor",
        "contracts",
        ["tenant_id", "vendor_id", "account_id", "is_active"],
    )

    # 5. Webhook Subscriptions
    op.add_column(
        "webhook_subscriptions",
        sa.Column(
            "tenant_id",
            sa.String(length=64),
            server_default="default-tenant",
            nullable=False,
        ),
    )
    op.create_index(
        "ix_webhooks_tenant_active",
        "webhook_subscriptions",
        ["tenant_id", "is_active"],
    )


def downgrade() -> None:
    """Downgrade schema to remove tenant_id partitioning."""
    # Webhooks
    op.drop_index("ix_webhooks_tenant_active", table_name="webhook_subscriptions")
    op.drop_column("webhook_subscriptions", "tenant_id")

    # Contracts
    op.drop_index("ix_contracts_tenant_vendor", table_name="contracts")
    op.drop_column("contracts", "tenant_id")

    # Anomalies
    op.drop_index("ix_anomalies_tenant_detected", table_name="anomalies")
    op.drop_index("ix_anomalies_tenant_status", table_name="anomalies")
    op.drop_column("anomalies", "tenant_id")

    # Rules
    op.drop_index("ix_rules_tenant_active", table_name="rules")
    op.drop_constraint("uq_rules_tenant_name", "rules", type_="unique")
    op.create_unique_constraint("uq_rules_name", "rules", ["name"])
    op.drop_column("rules", "tenant_id")

    # Transactions
    op.drop_index("ix_transactions_tenant_account", table_name="transactions")
    op.drop_index("ix_transactions_tenant_occurred", table_name="transactions")
    op.drop_constraint("uq_transactions_tenant_ref", "transactions", type_="unique")
    op.create_unique_constraint("uq_transactions_ref", "transactions", ["transaction_ref"])
    op.drop_column("transactions", "tenant_id")

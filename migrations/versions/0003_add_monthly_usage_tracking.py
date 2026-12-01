"""add monthly usage tracking and idempotency support

Revision ID: 0003_add_monthly_usage_tracking
Revises: 0002_add_widget_tables
Create Date: 2026-12-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003_add_monthly_usage_tracking"
down_revision: Union[str, None] = "0002_add_widget_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add subscription plan tier and optional custom limit override to tenants
    op.add_column(
        "tenants",
        sa.Column("plan_tier", sa.String(length=50), nullable=False, server_default="starter"),
    )
    op.add_column(
        "tenants",
        sa.Column("monthly_message_limit", sa.Integer(), nullable=True),
    )

    # 2. Allow multiple widgets per tenant (shared tenant allowance)
    op.execute("DROP INDEX IF EXISTS ix_widget_configs_tenant_id")
    op.execute("ALTER TABLE widget_configs DROP CONSTRAINT IF EXISTS widget_configs_tenant_id_key")
    op.create_index("ix_widget_configs_tenant_id", "widget_configs", ["tenant_id"], unique=False)

    # 3. Add request_id idempotency tracking to widget_messages
    op.add_column(
        "widget_messages",
        sa.Column("request_id", sa.String(length=128), nullable=True),
    )
    op.create_unique_constraint(
        "uq_widget_messages_tenant_request_id",
        "widget_messages",
        ["tenant_id", "request_id"],
    )

    # 4. Create tenant_monthly_usage table
    op.create_table(
        "tenant_monthly_usage",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("billing_period", sa.String(length=7), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("messages_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("monthly_limit", sa.Integer(), nullable=False, server_default="10000"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("tenant_id", "billing_period", name="uq_tenant_monthly_usage_period"),
        sa.CheckConstraint("messages_used >= 0", name="ck_tenant_monthly_usage_non_negative"),
        sa.CheckConstraint("monthly_limit >= 0", name="ck_tenant_monthly_usage_limit_non_negative"),
    )
    op.create_index(
        "ix_tenant_monthly_usage_tenant_period",
        "tenant_monthly_usage",
        ["tenant_id", "billing_period"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_tenant_monthly_usage_tenant_period", table_name="tenant_monthly_usage")
    op.drop_table("tenant_monthly_usage")

    op.drop_constraint("uq_widget_messages_tenant_request_id", "widget_messages", type_="unique")
    op.drop_column("widget_messages", "request_id")

    op.drop_index("ix_widget_configs_tenant_id", table_name="widget_configs")
    op.create_unique_constraint("widget_configs_tenant_id_key", "widget_configs", ["tenant_id"])
    op.create_index("ix_widget_configs_tenant_id", "widget_configs", ["tenant_id"], unique=True)

    op.drop_column("tenants", "monthly_message_limit")
    op.drop_column("tenants", "plan_tier")

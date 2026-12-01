"""add widget tables

Revision ID: 0002_add_widget_tables
Revises: 0001_initial_schema
Create Date: 2026-11-27 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_add_widget_tables"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. widget_configs
    op.create_table(
        "widget_configs",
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
            unique=True,
        ),
        sa.Column("website_name", sa.String(length=255), nullable=False, server_default="My Website"),
        sa.Column("website_url", sa.String(length=1024), nullable=False, server_default="https://example.com"),
        sa.Column("widget_key", sa.String(length=128), nullable=False, unique=True),
        sa.Column("authorized_domains", sa.JSON(), nullable=False, server_default='["*"]'),
        sa.Column("chatbot_name", sa.String(length=255), nullable=False, server_default="Nexus AI Assistant"),
        sa.Column("business_name", sa.String(length=255), nullable=False, server_default="NexusRAG"),
        sa.Column("welcome_message", sa.Text(), nullable=False, server_default="Welcome! How can I help you today?"),
        sa.Column("primary_color", sa.String(length=32), nullable=False, server_default="#4f46e5"),
        sa.Column("chat_button_color", sa.String(length=32), nullable=False, server_default="#4f46e5"),
        sa.Column("position", sa.String(length=32), nullable=False, server_default="bottom-right"),
        sa.Column("window_width", sa.Integer(), nullable=False, server_default="380"),
        sa.Column("window_height", sa.Integer(), nullable=False, server_default="600"),
        sa.Column("logo_url", sa.String(length=1024), nullable=True),
        sa.Column("avatar_url", sa.String(length=1024), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("show_sources", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "knowledge_base_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_bases.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
    )
    op.create_index("ix_widget_configs_tenant_id", "widget_configs", ["tenant_id"], unique=True)
    op.create_index("ix_widget_configs_widget_key", "widget_configs", ["widget_key"], unique=True)

    # 2. widget_sessions
    op.create_table(
        "widget_sessions",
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
        sa.Column(
            "widget_config_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("widget_configs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("visitor_id", sa.String(length=128), nullable=False),
        sa.Column("origin_domain", sa.String(length=255), nullable=True),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_active_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_widget_sessions_tenant_id", "widget_sessions", ["tenant_id"])
    op.create_index("ix_widget_sessions_widget_config_id", "widget_sessions", ["widget_config_id"])

    # 3. widget_messages
    op.create_table(
        "widget_messages",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("widget_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("sources", sa.JSON(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_widget_messages_session_id", "widget_messages", ["session_id"])
    op.create_index("ix_widget_messages_tenant_id", "widget_messages", ["tenant_id"])


def downgrade() -> None:
    op.drop_table("widget_messages")
    op.drop_table("widget_sessions")
    op.drop_table("widget_configs")

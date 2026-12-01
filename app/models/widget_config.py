"""app/models/widget_config.py – Widget configuration and visitor session models."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def generate_widget_key() -> str:
    """Generate a unique, cryptographically secure public widget key prefixed with nxg_."""
    return "nxg_" + secrets.token_urlsafe(32)


class WidgetConfig(Base):
    __tablename__ = "widget_configs"
    __table_args__ = (
        Index("ix_widget_configs_tenant_id", "tenant_id"),
        Index("ix_widget_configs_widget_key", "widget_key", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    website_name: Mapped[str] = mapped_column(String(255), default="My Website", nullable=False)
    website_url: Mapped[str] = mapped_column(String(1024), default="https://example.com", nullable=False)
    widget_key: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        nullable=False,
        default=generate_widget_key,
    )
    authorized_domains: Mapped[list] = mapped_column(
        JSON,
        default=lambda: ["*"],
        nullable=False,
    )
    chatbot_name: Mapped[str] = mapped_column(String(255), default="Nexus AI Assistant", nullable=False)
    business_name: Mapped[str] = mapped_column(String(255), default="NexusRAG", nullable=False)
    welcome_message: Mapped[str] = mapped_column(
        Text,
        default="Welcome! How can I help you today?",
        nullable=False,
    )
    primary_color: Mapped[str] = mapped_column(String(32), default="#4f46e5", nullable=False)
    chat_button_color: Mapped[str] = mapped_column(String(32), default="#4f46e5", nullable=False)
    position: Mapped[str] = mapped_column(String(32), default="bottom-right", nullable=False)
    window_width: Mapped[int] = mapped_column(Integer, default=380, nullable=False)
    window_height: Mapped[int] = mapped_column(Integer, default=600, nullable=False)
    logo_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_sources: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    knowledge_base_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("knowledge_bases.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", foreign_keys=[tenant_id])  # type: ignore[name-defined]
    sessions: Mapped[list["WidgetSession"]] = relationship("WidgetSession", back_populates="widget_config", cascade="all, delete-orphan")


class WidgetSession(Base):
    __tablename__ = "widget_sessions"
    __table_args__ = (
        Index("ix_widget_sessions_tenant_id", "tenant_id"),
        Index("ix_widget_sessions_widget_config_id", "widget_config_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    widget_config_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("widget_configs.id", ondelete="CASCADE"),
        nullable=False,
    )
    visitor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    origin_domain: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    ip_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
    )
    last_active_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    widget_config: Mapped["WidgetConfig"] = relationship("WidgetConfig", back_populates="sessions")
    messages: Mapped[list["WidgetMessage"]] = relationship("WidgetMessage", back_populates="session", cascade="all, delete-orphan")


class WidgetMessage(Base):
    __tablename__ = "widget_messages"
    __table_args__ = (
        Index("ix_widget_messages_session_id", "session_id"),
        Index("ix_widget_messages_tenant_id", "tenant_id"),
        UniqueConstraint("tenant_id", "request_id", name="uq_widget_messages_tenant_request_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("widget_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    request_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    sources: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
    )

    session: Mapped["WidgetSession"] = relationship("WidgetSession", back_populates="messages")


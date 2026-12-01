"""app/models/usage.py – Persistent monthly message usage tracking per tenant."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class TenantMonthlyUsage(Base):
    """
    Tracks monthly billable visitor message usage for a tenant within a UTC calendar month.
    Enforces exactly one record per (tenant_id, billing_period).
    """

    __tablename__ = "tenant_monthly_usage"
    __table_args__ = (
        UniqueConstraint("tenant_id", "billing_period", name="uq_tenant_monthly_usage_period"),
        CheckConstraint("messages_used >= 0", name="ck_tenant_monthly_usage_non_negative"),
        CheckConstraint("monthly_limit >= 0", name="ck_tenant_monthly_usage_limit_non_negative"),
        Index("ix_tenant_monthly_usage_tenant_period", "tenant_id", "billing_period"),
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
    billing_period: Mapped[str] = mapped_column(
        String(7),
        nullable=False,
    )  # Format: YYYY-MM (UTC)
    period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    period_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    messages_used: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    monthly_limit: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=10000,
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
    tenant: Mapped["Tenant"] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "Tenant",
        back_populates="monthly_usage_records",
    )

    def __repr__(self) -> str:
        return (
            f"<TenantMonthlyUsage tenant_id={self.tenant_id} "
            f"period={self.billing_period!r} used={self.messages_used}/{self.monthly_limit}>"
        )

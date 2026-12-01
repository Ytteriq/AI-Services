"""app/models/tenant.py – Tenant (business) model."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class TenantStatus(str):
    ACTIVE = "active"
    SUSPENDED = "suspended"


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str | None] = mapped_column(
        String(100), nullable=True, unique=True, index=True
    )
    status: Mapped[str] = mapped_column(
        Enum("active", "suspended", name="tenant_status"),
        nullable=False,
        default="active",
        server_default="active",
    )
    plan_tier: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="starter",
        server_default="starter",
    )
    monthly_message_limit: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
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
    owner: Mapped["User | None"] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "User",
        foreign_keys=[owner_id],
    )
    memberships: Mapped[list["TenantMembership"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "TenantMembership",
        back_populates="tenant",
        cascade="all, delete-orphan",
    )
    knowledge_bases: Mapped[list["KnowledgeBase"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "KnowledgeBase",
        back_populates="tenant",
        cascade="all, delete-orphan",
    )
    data_sources: Mapped[list["DataSource"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "DataSource",
        back_populates="tenant",
        cascade="all, delete-orphan",
    )
    ingestion_jobs: Mapped[list["IngestionJob"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "IngestionJob",
        back_populates="tenant",
        cascade="all, delete-orphan",
    )
    monthly_usage_records: Mapped[list["TenantMonthlyUsage"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "TenantMonthlyUsage",
        back_populates="tenant",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Tenant id={self.id} name={self.name!r} status={self.status!r}>"

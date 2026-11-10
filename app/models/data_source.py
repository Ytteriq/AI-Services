"""app/models/data_source.py – Data source (website or document) linked to a knowledge base."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class SourceType(str, enum.Enum):
    WEBSITE = "website"
    DOCUMENT = "document"


class SourceStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    DELETING = "deleting"


class DataSource(Base):
    __tablename__ = "data_sources"
    __table_args__ = (
        Index("ix_data_sources_tenant_id", "tenant_id"),
        Index("ix_data_sources_knowledge_base_id", "knowledge_base_id"),
        Index("ix_data_sources_status", "status"),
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
    knowledge_base_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_type: Mapped[str] = mapped_column(
        Enum("website", "document", name="source_type"),
        nullable=False,
    )
    original_filename: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    storage_path: Mapped[str | None] = mapped_column(Text, nullable=True)   # relative path to original
    extracted_path: Mapped[str | None] = mapped_column(Text, nullable=True)  # relative path to extracted content
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)  # SHA-256 hex
    status: Mapped[str] = mapped_column(
        Enum("pending", "processing", "completed", "failed", "deleting", name="source_status"),
        nullable=False,
        default="pending",
        server_default="pending",
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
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
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="data_sources")  # type: ignore[name-defined]  # noqa: F821
    knowledge_base: Mapped["KnowledgeBase"] = relationship("KnowledgeBase", back_populates="data_sources")  # type: ignore[name-defined]  # noqa: F821
    pages: Mapped[list["SourcePage"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "SourcePage",
        back_populates="source",
        cascade="all, delete-orphan",
    )
    jobs: Mapped[list["IngestionJob"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "IngestionJob",
        back_populates="source",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<DataSource id={self.id} type={self.source_type!r} status={self.status!r}>"

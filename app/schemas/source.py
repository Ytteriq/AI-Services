"""app/schemas/source.py – Pydantic schemas for source listing and detail endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class SourceResponse(BaseModel):
    source_id: uuid.UUID
    id: Optional[uuid.UUID] = None
    knowledge_base_id: uuid.UUID
    tenant_id: uuid.UUID
    source_type: str
    source_url: Optional[str] = None
    original_filename: Optional[str] = None
    status: str
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @classmethod
    def from_model(cls, source) -> "SourceResponse":
        return cls(
            source_id=source.id,
            id=source.id,
            knowledge_base_id=source.knowledge_base_id,
            tenant_id=source.tenant_id,
            source_type=source.source_type,
            source_url=source.source_url,
            original_filename=source.original_filename,
            status=source.status,
            error_message=source.error_message,
            created_at=source.created_at,
            updated_at=source.updated_at,
        )


class SourceListResponse(BaseModel):
    items: list[SourceResponse]
    total: int
    limit: int
    offset: int

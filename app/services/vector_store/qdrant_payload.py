"""
app/services/vector_store/qdrant_payload.py – Qdrant point payload structure and validation.

Ensures every vector point stored in Qdrant has:
- Strict tenant, knowledge base, and source ownership metadata.
- Embedded chunk text for zero-latency retrieval.
- Document / webpage source attribution (page numbers, URLs, titles).
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


class PayloadValidationError(ValueError):
    """Raised when point metadata fails validation."""


@dataclass
class QdrantChunkPayload:
    tenant_id: str
    knowledge_base_id: str
    source_id: str
    chunk_index: int
    text: str
    content_hash: str
    source_type: str  # "pdf", "docx", "txt", "markdown", "website"
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    page_number: Optional[int] = None
    section_heading: Optional[str] = None
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    created_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert payload to a dictionary suitable for Qdrant storage."""
        data = asdict(self)
        # Clean out None values for optional attributes to keep payload concise
        return {k: v for k, v in data.items() if v is not None}


def validate_and_build_payload(
    tenant_id: str | uuid.UUID,
    knowledge_base_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
    chunk_index: int,
    text: str,
    content_hash: str,
    source_type: str,
    source_name: Optional[str] = None,
    source_url: Optional[str] = None,
    page_number: Optional[int] = None,
    section_heading: Optional[str] = None,
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2",
    created_at: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Validate mandatory tenant metadata and return a sanitized payload dict.
    Raises PayloadValidationError on invalid or missing required fields.
    """
    tenant_str = str(tenant_id).strip()
    kb_str = str(knowledge_base_id).strip()
    source_str = str(source_id).strip()

    if not tenant_str or tenant_str.lower() in ("none", "null", ""):
        raise PayloadValidationError("tenant_id is mandatory and cannot be empty.")

    if not kb_str or kb_str.lower() in ("none", "null", ""):
        raise PayloadValidationError("knowledge_base_id is mandatory and cannot be empty.")

    if not source_str or source_str.lower() in ("none", "null", ""):
        raise PayloadValidationError("source_id is mandatory and cannot be empty.")

    # Validate UUID format
    try:
        uuid.UUID(tenant_str)
        uuid.UUID(kb_str)
        uuid.UUID(source_str)
    except ValueError as exc:
        raise PayloadValidationError(f"Invalid UUID in payload identifiers: {exc}") from exc

    if not text or not text.strip():
        raise PayloadValidationError("Chunk text cannot be empty.")

    if chunk_index < 0:
        raise PayloadValidationError("chunk_index cannot be negative.")

    if not content_hash:
        raise PayloadValidationError("content_hash is required for data integrity.")

    payload = QdrantChunkPayload(
        tenant_id=tenant_str,
        knowledge_base_id=kb_str,
        source_id=source_str,
        chunk_index=chunk_index,
        text=text.strip(),
        content_hash=content_hash,
        source_type=source_type.lower(),
        source_name=source_name,
        source_url=source_url,
        page_number=page_number,
        section_heading=section_heading,
        embedding_model=embedding_model,
        created_at=created_at,
    )
    return payload.to_dict()

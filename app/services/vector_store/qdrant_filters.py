"""
app/services/vector_store/qdrant_filters.py – Multi-tenant isolation filters for Qdrant.

Ensures every retrieval, update, and deletion operation applies mandatory, server-side
authorized tenant and knowledge-base filters.
Never permits omitting the tenant_id.
"""

from __future__ import annotations

import uuid
from typing import Optional

from qdrant_client.models import (
    FieldCondition,
    Filter,
    MatchValue,
)


class TenantFilterError(ValueError):
    """Raised when tenant isolation filter construction fails or tenant_id is missing."""


def validate_tenant_id(tenant_id: str | uuid.UUID) -> str:
    """Normalize and validate tenant_id as a valid UUID string."""
    if tenant_id is None:
        raise TenantFilterError("tenant_id is strictly mandatory. Cannot construct cross-tenant filter.")
    tenant_str = str(tenant_id).strip()
    if not tenant_str or tenant_str.lower() in ("none", "null", ""):
        raise TenantFilterError("tenant_id cannot be empty.")
    try:
        uuid.UUID(tenant_str)
    except ValueError as exc:
        raise TenantFilterError(f"tenant_id is not a valid UUID: {tenant_str}") from exc
    return tenant_str


def build_tenant_filter(
    tenant_id: str | uuid.UUID,
    knowledge_base_id: Optional[str | uuid.UUID] = None,
    source_id: Optional[str | uuid.UUID] = None,
) -> Filter:
    """
    Build a mandatory multi-tenant isolation filter for Qdrant search/retrieval.
    The tenant_id condition is ALWAYS enforced.
    Optional knowledge_base_id and source_id narrow the scope within the authorized tenant.
    """
    validated_tenant = validate_tenant_id(tenant_id)
    must_conditions = [
        FieldCondition(key="tenant_id", match=MatchValue(value=validated_tenant))
    ]

    if knowledge_base_id is not None:
        kb_str = str(knowledge_base_id).strip()
        if kb_str and kb_str.lower() not in ("none", "null", ""):
            # Validate UUID
            try:
                uuid.UUID(kb_str)
            except ValueError as exc:
                raise TenantFilterError(f"knowledge_base_id is not a valid UUID: {kb_str}") from exc
            must_conditions.append(
                FieldCondition(key="knowledge_base_id", match=MatchValue(value=kb_str))
            )

    if source_id is not None:
        src_str = str(source_id).strip()
        if src_str and src_str.lower() not in ("none", "null", ""):
            try:
                uuid.UUID(src_str)
            except ValueError as exc:
                raise TenantFilterError(f"source_id is not a valid UUID: {src_str}") from exc
            must_conditions.append(
                FieldCondition(key="source_id", match=MatchValue(value=src_str))
            )

    return Filter(must=must_conditions)


def build_source_deletion_filter(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
) -> Filter:
    """
    Build a mandatory filter to delete points belonging exclusively to a single authorized source.
    Prevents accidentally deleting points belonging to other sources or tenants.
    """
    validated_tenant = validate_tenant_id(tenant_id)
    if source_id is None:
        raise TenantFilterError("source_id is required to build a source deletion filter.")

    src_str = str(source_id).strip()
    try:
        uuid.UUID(src_str)
    except ValueError as exc:
        raise TenantFilterError(f"source_id is not a valid UUID: {src_str}") from exc

    return Filter(
        must=[
            FieldCondition(key="tenant_id", match=MatchValue(value=validated_tenant)),
            FieldCondition(key="source_id", match=MatchValue(value=src_str)),
        ]
    )


def build_kb_deletion_filter(
    tenant_id: str | uuid.UUID,
    knowledge_base_id: str | uuid.UUID,
) -> Filter:
    """
    Build a mandatory filter to delete points belonging to a specific knowledge base under a tenant.
    """
    validated_tenant = validate_tenant_id(tenant_id)
    if knowledge_base_id is None:
        raise TenantFilterError("knowledge_base_id is required to build a KB deletion filter.")

    kb_str = str(knowledge_base_id).strip()
    try:
        uuid.UUID(kb_str)
    except ValueError as exc:
        raise TenantFilterError(f"knowledge_base_id is not a valid UUID: {kb_str}") from exc

    return Filter(
        must=[
            FieldCondition(key="tenant_id", match=MatchValue(value=validated_tenant)),
            FieldCondition(key="knowledge_base_id", match=MatchValue(value=kb_str)),
        ]
    )

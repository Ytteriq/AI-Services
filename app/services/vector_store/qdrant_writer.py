"""
app/services/vector_store/qdrant_writer.py – Qdrant point construction, batch upserting, and deletion.

Responsibilities:
- Stable, deterministic point UUID generation (idempotent across re-ingestions).
- Safe batch upserts with bounded exponential backoff.
- Authorised point deletion scoped strictly to tenant and source.
"""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Dict, List, Optional

from qdrant_client import QdrantClient
from qdrant_client.models import (
    FilterSelector,
    PointStruct,
)

from app.config import get_settings
from app.services.vector_store.qdrant_client import get_qdrant_client
from app.services.vector_store.qdrant_collection import ensure_collection_exists
from app.services.vector_store.qdrant_filters import build_source_deletion_filter, build_kb_deletion_filter
from app.services.vector_store.qdrant_payload import validate_and_build_payload

logger = logging.getLogger(__name__)

# Namespace for deterministic UUIDv5 generation
QDRANT_POINT_NAMESPACE = uuid.UUID("3fa85f64-5717-4562-b3fc-2c963f66afa6")


def generate_point_id(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
    chunk_index: int,
) -> str:
    """
    Generate a deterministic, valid UUIDv5 for a chunk point.
    Re-ingesting the same source and chunk yields the exact same ID, preventing duplicates.
    """
    t_str = str(tenant_id).strip().lower()
    s_str = str(source_id).strip().lower()
    seed = f"{t_str}:{s_str}:{chunk_index}"
    return str(uuid.uuid5(QDRANT_POINT_NAMESPACE, seed))


def create_point(
    point_id: str,
    vector: List[float],
    payload: Dict[str, Any],
) -> PointStruct:
    """Construct a validated Qdrant PointStruct."""
    settings = get_settings()
    expected_dim = settings.EMBEDDING_DIMENSION

    if len(vector) != expected_dim:
        raise ValueError(
            f"Vector dimension mismatch: expected {expected_dim}, got {len(vector)}"
        )

    return PointStruct(
        id=point_id,
        vector=vector,
        payload=payload,
    )


def upsert_points_in_batches(
    points: List[PointStruct],
    collection_name: Optional[str] = None,
    client: Optional[QdrantClient] = None,
    batch_size: Optional[int] = None,
    max_retries: int = 3,
) -> int:
    """
    Upsert a list of points into Qdrant in batches (default 100).
    Uses bounded exponential backoff for transient failures.
    Ensures all batches succeed or raises an exception.
    Returns total points upserted.
    """
    if not points:
        return 0

    settings = get_settings()
    if client is None:
        client = get_qdrant_client()

    target_collection = collection_name or settings.QDRANT_COLLECTION_NAME
    chunk_batch_size = batch_size or settings.QDRANT_UPSERT_BATCH_SIZE

    # Ensure collection exists before upserting
    ensure_collection_exists(client=client, collection_name=target_collection)

    total_points = len(points)
    total_upserted = 0

    for start_idx in range(0, total_points, chunk_batch_size):
        batch = points[start_idx : start_idx + chunk_batch_size]
        attempt = 0
        backoff_sec = 0.5

        while True:
            attempt += 1
            try:
                client.upsert(
                    collection_name=target_collection,
                    points=batch,
                    wait=True,
                )
                total_upserted += len(batch)
                logger.debug(
                    "Upserted batch of %d points into '%s' (%d/%d)",
                    len(batch),
                    target_collection,
                    total_upserted,
                    total_points,
                )
                break
            except Exception as exc:
                if attempt >= max_retries:
                    logger.error(
                        "Failed to upsert batch (%d to %d) after %d attempts: %s",
                        start_idx,
                        start_idx + len(batch),
                        max_retries,
                        exc,
                    )
                    raise RuntimeError(
                        f"Failed to upsert points to Qdrant at batch offset {start_idx}: {exc}"
                    ) from exc

                logger.warning(
                    "Transient error upserting batch to Qdrant (attempt %d/%d), retrying in %.2fs: %s",
                    attempt,
                    max_retries,
                    backoff_sec,
                    exc,
                )
                time.sleep(backoff_sec)
                backoff_sec = min(backoff_sec * 2, 5.0)

    logger.info("Successfully upserted all %d points into Qdrant '%s'", total_upserted, target_collection)
    return total_upserted


def delete_source_points(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
    collection_name: Optional[str] = None,
    client: Optional[QdrantClient] = None,
) -> bool:
    """
    Delete all points belonging strictly to a specific authorized source under a tenant.
    Prevents leaking deletion to other sources or tenants.
    """
    settings = get_settings()
    if client is None:
        client = get_qdrant_client()

    target_collection = collection_name or settings.QDRANT_COLLECTION_NAME
    src_filter = build_source_deletion_filter(tenant_id, source_id)

    try:
        # Check if collection exists first to avoid error if deleting before any ingestion
        existing = [c.name for c in client.get_collections().collections]
        if target_collection not in existing:
            return True

        client.delete(
            collection_name=target_collection,
            points_selector=FilterSelector(filter=src_filter),
            wait=True,
        )
        logger.info(
            "Deleted Qdrant points for source %s (tenant %s) in '%s'",
            source_id,
            tenant_id,
            target_collection,
        )
        return True
    except Exception as exc:
        logger.error(
            "Failed to delete Qdrant points for source %s (tenant %s): %s",
            source_id,
            tenant_id,
            exc,
        )
        raise RuntimeError(f"Failed to delete source vectors from Qdrant: {exc}") from exc


def delete_knowledge_base_points(
    tenant_id: str | uuid.UUID,
    knowledge_base_id: str | uuid.UUID,
    collection_name: Optional[str] = None,
    client: Optional[QdrantClient] = None,
) -> bool:
    """Delete all points belonging strictly to a knowledge base under a tenant."""
    settings = get_settings()
    if client is None:
        client = get_qdrant_client()

    target_collection = collection_name or settings.QDRANT_COLLECTION_NAME
    kb_filter = build_kb_deletion_filter(tenant_id, knowledge_base_id)

    try:
        existing = [c.name for c in client.get_collections().collections]
        if target_collection not in existing:
            return True

        client.delete(
            collection_name=target_collection,
            points_selector=FilterSelector(filter=kb_filter),
            wait=True,
        )
        logger.info(
            "Deleted Qdrant points for knowledge base %s (tenant %s)",
            knowledge_base_id,
            tenant_id,
        )
        return True
    except Exception as exc:
        logger.error(
            "Failed to delete Qdrant points for KB %s (tenant %s): %s",
            knowledge_base_id,
            tenant_id,
            exc,
        )
        raise RuntimeError(f"Failed to delete KB vectors from Qdrant: {exc}") from exc

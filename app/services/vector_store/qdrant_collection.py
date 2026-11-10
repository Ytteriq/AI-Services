"""
app/services/vector_store/qdrant_collection.py – Qdrant collection and index management.

Requirements:
- Shared multi-tenant collection.
- Vector dimension: 384 (sentence-transformers/all-MiniLM-L6-v2).
- Distance metric: COSINE.
- Create only if not already present. Never delete or recreate automatically.
- Payload indexes for: tenant_id, knowledge_base_id, source_id.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import UnexpectedResponse
from qdrant_client.models import (
    Distance,
    PayloadSchemaType,
    VectorParams,
)

from app.config import get_settings
from app.services.vector_store.qdrant_client import get_qdrant_client

logger = logging.getLogger(__name__)

INDEXED_FIELDS = [
    ("tenant_id", PayloadSchemaType.KEYWORD),
    ("knowledge_base_id", PayloadSchemaType.KEYWORD),
    ("source_id", PayloadSchemaType.KEYWORD),
    ("source_type", PayloadSchemaType.KEYWORD),
]


def ensure_collection_exists(
    client: Optional[QdrantClient] = None,
    collection_name: Optional[str] = None,
    vector_size: Optional[int] = None,
) -> bool:
    """
    Ensure the target collection exists with the correct vector configuration.
    Creates the collection and required payload indexes only if it does not already exist.
    Never deletes or overwrites existing collections.
    Returns True if created or already exists.
    """
    settings = get_settings()
    if client is None:
        client = get_qdrant_client()

    name = collection_name or settings.QDRANT_COLLECTION_NAME
    dim = vector_size or settings.EMBEDDING_DIMENSION

    # Check if collection exists
    try:
        collections = client.get_collections().collections
        exists = any(c.name == name for c in collections)
    except Exception as exc:
        logger.error("Failed to list Qdrant collections: %s", exc)
        raise

    if not exists:
        logger.info("Creating Qdrant collection '%s' (dim=%d, distance=COSINE)...", name, dim)
        try:
            client.create_collection(
                collection_name=name,
                vectors_config=VectorParams(
                    size=dim,
                    distance=Distance.COSINE,
                ),
            )
            logger.info("Collection '%s' created successfully.", name)
        except Exception as exc:
            # If another process created it simultaneously, handle gracefully
            if "already exists" in str(exc).lower():
                logger.info("Collection '%s' already exists (race handled).", name)
            else:
                logger.error("Failed to create collection '%s': %s", name, exc)
                raise
    else:
        logger.debug("Qdrant collection '%s' already exists.", name)

    # Ensure payload indexes exist
    _create_payload_indexes(client, name)
    return True


def _create_payload_indexes(client: QdrantClient, collection_name: str) -> None:
    """
    Create payload keyword indexes for fast tenant and source filtering.
    Handles existing indexes safely.
    """
    for field_name, schema_type in INDEXED_FIELDS:
        try:
            client.create_payload_index(
                collection_name=collection_name,
                field_name=field_name,
                field_schema=schema_type,
            )
            logger.debug("Created payload index '%s' on collection '%s'", field_name, collection_name)
        except Exception as exc:
            err_str = str(exc).lower()
            # If index already exists or was already configured, ignore safely
            if "already exists" in err_str or "already has an index" in err_str:
                logger.debug("Payload index '%s' already exists on '%s'", field_name, collection_name)
            else:
                logger.warning("Could not create payload index '%s': %s", field_name, exc)


def get_collection_info(
    client: Optional[QdrantClient] = None,
    collection_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Retrieve detailed collection status, vector size, distance, and point count."""
    settings = get_settings()
    if client is None:
        client = get_qdrant_client()

    name = collection_name or settings.QDRANT_COLLECTION_NAME

    try:
        info = client.get_collection(collection_name=name)
        vector_size = None
        distance = None
        if hasattr(info.config.params, "vectors"):
            vectors = info.config.params.vectors
            if isinstance(vectors, VectorParams):
                vector_size = vectors.size
                distance = vectors.distance.name if hasattr(vectors.distance, "name") else str(vectors.distance)

        return {
            "name": name,
            "status": str(info.status),
            "points_count": getattr(info, "points_count", 0),
            "indexed_vectors_count": getattr(info, "indexed_vectors_count", 0),
            "vector_size": vector_size,
            "distance": distance,
        }
    except Exception as exc:
        logger.error("Failed to get info for collection '%s': %s", name, exc)
        raise

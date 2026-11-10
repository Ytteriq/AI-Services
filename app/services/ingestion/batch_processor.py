"""
app/services/ingestion/batch_processor.py – Batch chunking, embedding, and point upserting.

Batching strategy:
- Embeddings: Processed in batches of 32 chunks (controls memory, optimizes PyTorch throughput).
- Qdrant Upserts: Processed in batches of 100 points (reduces HTTP roundtrips, handles retries safely).
- Stable deterministic point IDs: guarantees idempotent execution and prevents duplicate points.
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct

from app.config import get_settings
from app.services.ingestion.chunking import TextChunk, chunk_text
from app.services.ingestion.embeddings import generate_embeddings
from app.services.vector_store.qdrant_client import get_qdrant_client
from app.services.vector_store.qdrant_payload import validate_and_build_payload
from app.services.vector_store.qdrant_writer import create_point, generate_point_id, upsert_points_in_batches

logger = logging.getLogger(__name__)


@dataclass
class BatchProcessingResult:
    tenant_id: str
    knowledge_base_id: str
    source_id: str
    total_chunks: int = 0
    total_vectors_generated: int = 0
    total_points_upserted: int = 0
    embedding_batches: int = 0
    upsert_batches: int = 0
    duration_seconds: float = 0.0
    errors: List[str] = field(default_factory=list)
    success: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "knowledge_base_id": self.knowledge_base_id,
            "source_id": self.source_id,
            "total_chunks": self.total_chunks,
            "total_vectors_generated": self.total_vectors_generated,
            "total_points_upserted": self.total_points_upserted,
            "embedding_batches": self.embedding_batches,
            "upsert_batches": self.upsert_batches,
            "duration_seconds": round(self.duration_seconds, 2),
            "errors": self.errors,
            "success": self.success,
        }


def process_chunks_to_qdrant(
    chunks: List[TextChunk],
    tenant_id: str | uuid.UUID,
    knowledge_base_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
    source_type: str,
    source_name: Optional[str] = None,
    source_url: Optional[str] = None,
    client: Optional[QdrantClient] = None,
    collection_name: Optional[str] = None,
    embedding_batch_size: Optional[int] = None,
    upsert_batch_size: Optional[int] = None,
) -> BatchProcessingResult:
    """
    Given a list of TextChunks:
    1. Embeds chunks in batches of 32 (EMBEDDING_BATCH_SIZE).
    2. Builds validated PointStruct items with deterministic UUIDs.
    3. Upserts points into Qdrant in batches of 100 (QDRANT_UPSERT_BATCH_SIZE).
    4. Returns a BatchProcessingResult.
    """
    start_ts = time.monotonic()
    t_str = str(tenant_id)
    kb_str = str(knowledge_base_id)
    s_str = str(source_id)

    res = BatchProcessingResult(
        tenant_id=t_str,
        knowledge_base_id=kb_str,
        source_id=s_str,
        total_chunks=len(chunks),
    )

    if not chunks:
        res.duration_seconds = time.monotonic() - start_ts
        return res

    settings = get_settings()
    emb_batch_size = embedding_batch_size or settings.EMBEDDING_BATCH_SIZE
    up_batch_size = upsert_batch_size or settings.QDRANT_UPSERT_BATCH_SIZE

    # Step 1: Extract texts for batch embedding
    texts = [c.text for c in chunks]

    # Calculate expected batch counts
    total_chunks = len(chunks)
    res.embedding_batches = (total_chunks + emb_batch_size - 1) // emb_batch_size
    res.upsert_batches = (total_chunks + up_batch_size - 1) // up_batch_size

    try:
        # Step 2: Generate 384-d embeddings
        logger.debug(
            "Generating embeddings for %d chunks in batches of %d...",
            total_chunks,
            emb_batch_size,
        )
        vectors = generate_embeddings(texts, batch_size=emb_batch_size, normalize=True)
        res.total_vectors_generated = len(vectors)

        # Step 3: Construct PointStruct items
        now_iso = datetime.now(timezone.utc).isoformat()
        points: List[PointStruct] = []

        for idx, (chunk, vector) in enumerate(zip(chunks, vectors)):
            point_id = generate_point_id(
                tenant_id=t_str,
                source_id=s_str,
                chunk_index=chunk.chunk_index,
            )

            # Build and validate payload
            payload = validate_and_build_payload(
                tenant_id=t_str,
                knowledge_base_id=kb_str,
                source_id=s_str,
                chunk_index=chunk.chunk_index,
                text=chunk.text,
                content_hash=chunk.content_hash,
                source_type=source_type,
                source_name=source_name,
                source_url=source_url,
                page_number=chunk.page_number,
                section_heading=chunk.section_heading,
                embedding_model=settings.EMBEDDING_MODEL,
                created_at=now_iso,
            )

            point = create_point(
                point_id=point_id,
                vector=vector,
                payload=payload,
            )
            points.append(point)

        # Step 4: Upsert points into Qdrant in batches
        logger.debug(
            "Upserting %d points into Qdrant in batches of %d...",
            len(points),
            up_batch_size,
        )
        upserted_count = upsert_points_in_batches(
            points=points,
            collection_name=collection_name,
            client=client,
            batch_size=up_batch_size,
        )
        res.total_points_upserted = upserted_count
        res.success = (upserted_count == total_chunks)

    except Exception as exc:
        logger.error("Batch processing failed for source %s: %s", s_str, exc)
        res.errors.append(str(exc))
        res.success = False

    res.duration_seconds = time.monotonic() - start_ts
    return res

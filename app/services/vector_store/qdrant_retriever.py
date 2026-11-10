"""
app/services/vector_store/qdrant_retriever.py – Vector search and retrieval for chatbot RAG.

Retrieval workflow:
1. Validates caller's authorized tenant and knowledge base context.
2. Embeds the user query via sentence-transformers/all-MiniLM-L6-v2.
3. Performs filtered vector search against Qdrant Cloud.
4. Strictly applies server-side tenant_id and knowledge_base_id filters during search.
5. Returns ranked relevant chunks with text and attribution metadata.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from qdrant_client import QdrantClient

from app.config import get_settings
from app.services.vector_store.qdrant_client import get_qdrant_client
from app.services.vector_store.qdrant_filters import build_tenant_filter

logger = logging.getLogger(__name__)


@dataclass
class RetrievedChunk:
    chunk_id: str
    score: float
    text: str
    tenant_id: str
    knowledge_base_id: str
    source_id: str
    chunk_index: int
    source_type: str
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    page_number: Optional[int] = None
    section_heading: Optional[str] = None
    content_hash: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "score": round(self.score, 4),
            "text": self.text,
            "tenant_id": self.tenant_id,
            "knowledge_base_id": self.knowledge_base_id,
            "source_id": self.source_id,
            "chunk_index": self.chunk_index,
            "source_type": self.source_type,
            "source_name": self.source_name,
            "source_url": self.source_url,
            "page_number": self.page_number,
            "section_heading": self.section_heading,
            "content_hash": self.content_hash,
        }


def retrieve_relevant_chunks(
    tenant_id: str | uuid.UUID,
    knowledge_base_id: str | uuid.UUID,
    query: str,
    top_k: int = 5,
    score_threshold: Optional[float] = None,
    source_id: Optional[str | uuid.UUID] = None,
    client: Optional[QdrantClient] = None,
    collection_name: Optional[str] = None,
) -> List[RetrievedChunk]:
    """
    Search Qdrant for chunks relevant to the user query within the authorized tenant and KB.
    The tenant filter is mandatory and executed by Qdrant (never post-filtered).
    """
    if not query or not query.strip():
        return []

    settings = get_settings()
    if client is None:
        client = get_qdrant_client()

    target_collection = collection_name or settings.QDRANT_COLLECTION_NAME

    # Ensure collection exists
    try:
        existing = [c.name for c in client.get_collections().collections]
        if target_collection not in existing:
            logger.warning("Target collection '%s' does not exist in Qdrant.", target_collection)
            return []
    except Exception as exc:
        logger.error("Failed to query collections for retrieval: %s", exc)
        return []

    # 1. Mandatory server-side tenant isolation filter
    search_filter = build_tenant_filter(
        tenant_id=tenant_id,
        knowledge_base_id=knowledge_base_id,
        source_id=source_id,
    )

    # 2. Generate embedding for query using embedding service
    from app.services.ingestion.embeddings import generate_query_embedding

    try:
        query_vector = generate_query_embedding(query)
    except Exception as exc:
        logger.error("Failed to generate query embedding: %s", exc)
        raise RuntimeError(f"Embedding generation failed for search query: {exc}") from exc

    # 3. Perform Qdrant vector search
    try:
        # Use query_points (or search) depending on installed qdrant-client API
        if hasattr(client, "query_points"):
            results = client.query_points(
                collection_name=target_collection,
                query=query_vector,
                query_filter=search_filter,
                limit=top_k,
                score_threshold=score_threshold,
                with_payload=True,
            ).points
        else:
            results = client.search(
                collection_name=target_collection,
                query_vector=query_vector,
                query_filter=search_filter,
                limit=top_k,
                score_threshold=score_threshold,
                with_payload=True,
            )

        chunks: List[RetrievedChunk] = []
        for hit in results:
            payload = hit.payload or {}
            chunk = RetrievedChunk(
                chunk_id=str(hit.id),
                score=float(hit.score),
                text=payload.get("text", ""),
                tenant_id=payload.get("tenant_id", str(tenant_id)),
                knowledge_base_id=payload.get("knowledge_base_id", str(knowledge_base_id)),
                source_id=payload.get("source_id", ""),
                chunk_index=payload.get("chunk_index", 0),
                source_type=payload.get("source_type", "unknown"),
                source_name=payload.get("source_name"),
                source_url=payload.get("source_url"),
                page_number=payload.get("page_number"),
                section_heading=payload.get("section_heading"),
                content_hash=payload.get("content_hash"),
            )
            chunks.append(chunk)

        logger.info(
            "Retrieved %d chunks for tenant %s (kb=%s)",
            len(chunks),
            tenant_id,
            knowledge_base_id,
        )
        return chunks

    except Exception as exc:
        logger.error("Error executing vector search in Qdrant: %s", exc)
        raise RuntimeError(f"Qdrant vector search failed: {exc}") from exc

"""
app/services/rag/sparse_retriever.py – BM25-compatible sparse retrieval.

Features:
- Mandatory server-side tenant isolation via Qdrant filter.
- Scans candidate chunks for the tenant/knowledge-base.
- Ranks candidate chunks using BM25Okapi on tokenized text.
- Compatible with existing Qdrant collection (no destructive schema changes).
- Returns ranked RetrievedChunk objects preserving full attribution metadata.
"""

from __future__ import annotations

import logging
import re
import uuid
from typing import Any, Dict, List, Optional

from qdrant_client import QdrantClient
from rank_bm25 import BM25Plus

from app.config import get_settings
from app.services.vector_store.qdrant_client import get_qdrant_client
from app.services.vector_store.qdrant_filters import build_tenant_filter
from app.services.vector_store.qdrant_retriever import RetrievedChunk

logger = logging.getLogger(__name__)

# Basic alphanumeric tokenization regex for BM25
_TOKEN_PATTERN = re.compile(r"\w+")


def _tokenize(text: str) -> List[str]:
    """Tokenize text into lowercase terms."""
    if not text:
        return []
    return _TOKEN_PATTERN.findall(text.lower())


def retrieve_sparse_bm25_chunks(
    tenant_id: str | uuid.UUID,
    knowledge_base_id: Optional[str | uuid.UUID] = None,
    query: str = "",
    top_k: int = 15,
    source_id: Optional[str | uuid.UUID] = None,
    client: Optional[QdrantClient] = None,
    collection_name: Optional[str] = None,
    max_corpus_points: int = 2000,
) -> List[RetrievedChunk]:
    """
    Perform BM25 sparse retrieval over tenant-scoped chunks stored in Qdrant.
    Strictly enforces tenant isolation via server-side filters.
    """
    if not query or not query.strip():
        return []

    query_tokens = _tokenize(query)
    if not query_tokens:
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
        logger.error("Failed to query collections for sparse retrieval: %s", exc)
        return []

    # 1. Mandatory server-side tenant filter
    search_filter = build_tenant_filter(
        tenant_id=tenant_id,
        knowledge_base_id=knowledge_base_id,
        source_id=source_id,
    )

    # 2. Scroll tenant points from Qdrant
    points = []
    offset = None
    batch_limit = min(500, max_corpus_points)

    try:
        while len(points) < max_corpus_points:
            scroll_result = client.scroll(
                collection_name=target_collection,
                scroll_filter=search_filter,
                limit=batch_limit,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            batch_points, next_offset = scroll_result
            if not batch_points:
                break
            points.extend(batch_points)
            if next_offset is None:
                break
            offset = next_offset
    except Exception as exc:
        logger.error("Failed to scroll points from Qdrant for BM25: %s", exc)
        return []

    if not points:
        logger.info(
            "BM25 sparse retrieval: No points found for tenant %s (kb=%s)",
            tenant_id,
            knowledge_base_id,
        )
        return []

    # 3. Tokenize corpus chunks
    corpus_chunks: List[RetrievedChunk] = []
    tokenized_corpus: List[List[str]] = []

    for pt in points:
        payload = pt.payload or {}
        text = payload.get("text", "")
        if not text:
            continue

        chunk = RetrievedChunk(
            chunk_id=str(pt.id),
            score=0.0,
            text=text,
            tenant_id=payload.get("tenant_id", str(tenant_id)),
            knowledge_base_id=payload.get("knowledge_base_id", str(knowledge_base_id) if knowledge_base_id else ""),
            source_id=payload.get("source_id", ""),
            chunk_index=payload.get("chunk_index", 0),
            source_type=payload.get("source_type", "unknown"),
            source_name=payload.get("source_name"),
            source_url=payload.get("source_url"),
            page_number=payload.get("page_number"),
            section_heading=payload.get("section_heading"),
            content_hash=payload.get("content_hash"),
        )
        tokens = _tokenize(text)
        if tokens:
            corpus_chunks.append(chunk)
            tokenized_corpus.append(tokens)

    if not tokenized_corpus:
        return []

    # 4. Compute BM25 scores (using BM25Plus for guaranteed positive IDF across all corpus sizes)
    try:
        bm25 = BM25Plus(tokenized_corpus)
        scores = bm25.get_scores(query_tokens)
    except Exception as exc:
        logger.error("BM25 scoring failed: %s", exc)
        return []

    # 5. Filter and rank results
    scored_chunks: List[RetrievedChunk] = []
    for chunk, score in zip(corpus_chunks, scores):
        if score > 0.0:
            chunk.score = float(score)
            scored_chunks.append(chunk)

    # Sort descending by BM25 score
    scored_chunks.sort(key=lambda c: c.score, reverse=True)
    top_chunks = scored_chunks[:top_k]

    logger.info(
        "BM25 sparse retrieval retrieved %d chunks for tenant %s (kb=%s)",
        len(top_chunks),
        tenant_id,
        knowledge_base_id,
    )
    return top_chunks


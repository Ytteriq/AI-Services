"""
app/services/rag/fusion.py – Reciprocal Rank Fusion (RRF) for hybrid retrieval.

Formula:
    RRF(d) = SUM( 1 / (k + rank_m(d)) ) for each retrieval model m

Requirements:
- Deduplicates chunks using stable point IDs (UUIDv5 chunk_id).
- Preserves full source metadata.
- Handles empty dense, sparse, or combined retrieval lists.
- Enforces strict tenant scope across all fused items.
- Configurable constant k (default 60).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.config import get_settings
from app.services.vector_store.qdrant_retriever import RetrievedChunk

logger = logging.getLogger(__name__)


@dataclass
class FusedChunk:
    chunk_id: str
    rrf_score: float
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
    dense_rank: Optional[int] = None
    dense_score: Optional[float] = None
    sparse_rank: Optional[int] = None
    sparse_score: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "rrf_score": round(self.rrf_score, 6),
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
            "dense_rank": self.dense_rank,
            "dense_score": round(self.dense_score, 4) if self.dense_score is not None else None,
            "sparse_rank": self.sparse_rank,
            "sparse_score": round(self.sparse_score, 4) if self.sparse_score is not None else None,
        }


def reciprocal_rank_fusion(
    dense_chunks: List[RetrievedChunk],
    sparse_chunks: List[RetrievedChunk],
    k: Optional[int] = None,
    expected_tenant_id: Optional[str] = None,
) -> List[FusedChunk]:
    """
    Fuse dense and sparse retrieval results using Reciprocal Rank Fusion (RRF).

    Parameters:
        dense_chunks: Chunks ordered by dense vector similarity.
        sparse_chunks: Chunks ordered by BM25 sparse score.
        k: Smoothing constant (default 60, loaded from settings).
        expected_tenant_id: Optional validation to assert all results belong to the tenant.

    Returns:
        List of FusedChunk ordered by RRF score descending.
    """
    settings = get_settings()
    eff_k = k if k is not None else getattr(settings, "RRF_K", 60)

    if not dense_chunks and not sparse_chunks:
        return []

    fused_map: Dict[str, FusedChunk] = {}

    # 1. Process dense retrieval rankings (1-based rank)
    for rank_idx, chunk in enumerate(dense_chunks, start=1):
        if expected_tenant_id and str(chunk.tenant_id) != str(expected_tenant_id):
            logger.error(
                "Tenant isolation breach detected in dense chunk %s: expected %s, got %s",
                chunk.chunk_id,
                expected_tenant_id,
                chunk.tenant_id,
            )
            continue

        rrf_contribution = 1.0 / (eff_k + rank_idx)
        if chunk.chunk_id in fused_map:
            item = fused_map[chunk.chunk_id]
            item.rrf_score += rrf_contribution
            item.dense_rank = rank_idx
            item.dense_score = chunk.score
        else:
            fused_map[chunk.chunk_id] = FusedChunk(
                chunk_id=chunk.chunk_id,
                rrf_score=rrf_contribution,
                text=chunk.text,
                tenant_id=chunk.tenant_id,
                knowledge_base_id=chunk.knowledge_base_id,
                source_id=chunk.source_id,
                chunk_index=chunk.chunk_index,
                source_type=chunk.source_type,
                source_name=chunk.source_name,
                source_url=chunk.source_url,
                page_number=chunk.page_number,
                section_heading=chunk.section_heading,
                content_hash=chunk.content_hash,
                dense_rank=rank_idx,
                dense_score=chunk.score,
            )

    # 2. Process sparse retrieval rankings (1-based rank)
    for rank_idx, chunk in enumerate(sparse_chunks, start=1):
        if expected_tenant_id and str(chunk.tenant_id) != str(expected_tenant_id):
            logger.error(
                "Tenant isolation breach detected in sparse chunk %s: expected %s, got %s",
                chunk.chunk_id,
                expected_tenant_id,
                chunk.tenant_id,
            )
            continue

        rrf_contribution = 1.0 / (eff_k + rank_idx)
        if chunk.chunk_id in fused_map:
            item = fused_map[chunk.chunk_id]
            item.rrf_score += rrf_contribution
            item.sparse_rank = rank_idx
            item.sparse_score = chunk.score
        else:
            fused_map[chunk.chunk_id] = FusedChunk(
                chunk_id=chunk.chunk_id,
                rrf_score=rrf_contribution,
                text=chunk.text,
                tenant_id=chunk.tenant_id,
                knowledge_base_id=chunk.knowledge_base_id,
                source_id=chunk.source_id,
                chunk_index=chunk.chunk_index,
                source_type=chunk.source_type,
                source_name=chunk.source_name,
                source_url=chunk.source_url,
                page_number=chunk.page_number,
                section_heading=chunk.section_heading,
                content_hash=chunk.content_hash,
                sparse_rank=rank_idx,
                sparse_score=chunk.score,
            )

    # 3. Sort by RRF score descending, tie-break deterministically by chunk_id
    fused_results = list(fused_map.values())
    fused_results.sort(key=lambda x: (-x.rrf_score, x.chunk_id))

    logger.debug(
        "RRF fused %d dense + %d sparse into %d unique candidates (k=%d)",
        len(dense_chunks),
        len(sparse_chunks),
        len(fused_results),
        eff_k,
    )
    return fused_results


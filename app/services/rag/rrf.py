"""
app/services/rag/rrf.py – Reciprocal Rank Fusion implementation.

Interface:
    fuse_rankings(dense_results, sparse_results, k=60, expected_tenant_id=None)

Formula:
    RRF(d) = SUM( 1 / (k + rank_i(d)) ) for each retriever i (1-based rank)
"""

from __future__ import annotations

from typing import List, Optional

from app.services.rag.fusion import FusedChunk, reciprocal_rank_fusion
from app.services.vector_store.qdrant_retriever import RetrievedChunk


def fuse_rankings(
    dense_results: List[RetrievedChunk],
    sparse_results: List[RetrievedChunk],
    k: int = 60,
    expected_tenant_id: Optional[str] = None,
) -> List[FusedChunk]:
    """
    Fuse dense and sparse retrieval results using Reciprocal Rank Fusion.
    Wrapper conforming to the RRF interface in Section 5.6.
    """
    return reciprocal_rank_fusion(
        dense_chunks=dense_results,
        sparse_chunks=sparse_results,
        k=k,
        expected_tenant_id=expected_tenant_id,
    )


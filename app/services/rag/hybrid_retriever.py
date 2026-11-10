"""
app/services/rag/hybrid_retriever.py – Hybrid retrieval coordinator (Dense + Sparse BM25 + RRF).

Defaults:
    DENSE_TOP_K = 15
    SPARSE_TOP_K = 15
    HYBRID_TOP_K = 10

Responsibilities:
- Coordinate dense retrieval from Qdrant and sparse BM25 retrieval.
- Combine using Reciprocal Rank Fusion (RRF).
- Enforce strict server-side tenant isolation.
- Controlled degradation policy: if one retriever fails, fall back to the remaining retriever with warning logged.
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import List, Optional

from qdrant_client import QdrantClient

from app.config import get_settings
from app.services.rag.dense_retriever import retrieve_dense_chunks
from app.services.rag.fusion import FusedChunk
from app.services.rag.rrf import fuse_rankings
from app.services.rag.sparse_retriever import retrieve_sparse_bm25_chunks
from app.services.vector_store.qdrant_retriever import RetrievedChunk

logger = logging.getLogger(__name__)


@dataclass
class HybridRetrievalResult:
    fused_chunks: List[FusedChunk]
    dense_chunks: List[RetrievedChunk] = field(default_factory=list)
    sparse_chunks: List[RetrievedChunk] = field(default_factory=list)
    dense_latency_ms: float = 0.0
    sparse_latency_ms: float = 0.0
    fusion_latency_ms: float = 0.0
    degradation_note: Optional[str] = None


def retrieve_hybrid(
    tenant_id: str | uuid.UUID,
    query: str,
    knowledge_base_id: Optional[str | uuid.UUID] = None,
    dense_top_k: Optional[int] = None,
    sparse_top_k: Optional[int] = None,
    hybrid_top_k: Optional[int] = None,
    rrf_k: Optional[int] = None,
    client: Optional[QdrantClient] = None,
    collection_name: Optional[str] = None,
) -> HybridRetrievalResult:
    """
    Execute hybrid retrieval combining dense vector search and BM25 sparse search with RRF fusion.
    """
    settings = get_settings()
    eff_dense_k = dense_top_k or getattr(settings, "RETRIEVAL_DENSE_TOP_K", 15)
    eff_sparse_k = sparse_top_k or getattr(settings, "RETRIEVAL_SPARSE_TOP_K", 15)
    eff_hybrid_k = hybrid_top_k or getattr(settings, "HYBRID_TOP_K", 10)
    eff_rrf_k = rrf_k or getattr(settings, "RRF_K", 60)

    tenant_str = str(tenant_id)
    degradation_note = None

    # 1. Execute Dense Retrieval
    dense_results: List[RetrievedChunk] = []
    dense_start = time.monotonic()
    dense_failed = False
    try:
        dense_results = retrieve_dense_chunks(
            tenant_id=tenant_id,
            query=query,
            knowledge_base_id=knowledge_base_id,
            top_k=eff_dense_k,
            client=client,
            collection_name=collection_name,
        )
    except Exception as exc:
        dense_failed = True
        logger.error("Dense retriever failed for tenant %s: %s", tenant_str, exc)
        degradation_note = f"Dense retrieval unavailable: {exc}"
    dense_latency_ms = (time.monotonic() - dense_start) * 1000.0

    # 2. Execute Sparse BM25 Retrieval
    sparse_results: List[RetrievedChunk] = []
    sparse_start = time.monotonic()
    sparse_failed = False
    try:
        sparse_results = retrieve_sparse_bm25_chunks(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            query=query,
            top_k=eff_sparse_k,
            client=client,
            collection_name=collection_name,
        )
    except Exception as exc:
        sparse_failed = True
        logger.error("Sparse BM25 retriever failed for tenant %s: %s", tenant_str, exc)
        note = f"Sparse retrieval unavailable: {exc}"
        degradation_note = f"{degradation_note}; {note}" if degradation_note else note
    sparse_latency_ms = (time.monotonic() - sparse_start) * 1000.0

    # If both retrievers fail, raise an error
    if dense_failed and sparse_failed:
        raise RuntimeError(f"Both dense and sparse retrieval failed for tenant {tenant_str}: {degradation_note}")

    # 3. Fuse Results using Reciprocal Rank Fusion (RRF)
    fusion_start = time.monotonic()
    fused_candidates = fuse_rankings(
        dense_results=dense_results,
        sparse_results=sparse_results,
        k=eff_rrf_k,
        expected_tenant_id=tenant_str,
    )
    fusion_latency_ms = (time.monotonic() - fusion_start) * 1000.0

    selected_fused = fused_candidates[:eff_hybrid_k]

    return HybridRetrievalResult(
        fused_chunks=selected_fused,
        dense_chunks=dense_results,
        sparse_chunks=sparse_results,
        dense_latency_ms=dense_latency_ms,
        sparse_latency_ms=sparse_latency_ms,
        fusion_latency_ms=fusion_latency_ms,
        degradation_note=degradation_note,
    )


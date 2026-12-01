"""
app/services/rag/orchestrator.py – Complete RAG Pipeline Orchestrator.

Flow:
1. Validate and normalize the customer question.
2. Resolve authorized tenant context (strict isolation).
3. Execute dense vector retrieval from Qdrant.
4. Execute BM25 sparse keyword retrieval.
5. Fuse candidate rankings using Reciprocal Rank Fusion (RRF).
6. Cross-encoder reranking with controlled fallback.
7. Construct bounded, attributed context with token budget protection.
8. Generate grounded answer using Groq (openai/gpt-oss-120b).
9. Format source references and compile internal diagnostics.
10. Return structured RAGChatResponse.
"""

from __future__ import annotations

import logging
import time
import uuid
from typing import Optional

from app.config import get_settings
from app.schemas.rag import RAGChatResponse, RAGRetrievalMetadata
from app.services.rag.context_builder import build_context
from app.services.rag.context_service import process_context
from app.services.rag.hybrid_retriever import retrieve_hybrid
from app.services.rag.llm_service import generate_answer
from app.services.rag.query_processor import process_query
from app.services.rag.reranker import rerank_chunks

logger = logging.getLogger(__name__)


def answer_question(
    question: str,
    tenant_id: str | uuid.UUID,
    knowledge_base_id: Optional[str | uuid.UUID] = None,
    client: Optional[Any] = None,
    collection_name: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, str]]] = None,
    response_mode: Optional[str] = None,
) -> RAGChatResponse:
    """
    Execute the complete end-to-end RAG pipeline for an authorized tenant.

    Parameters:
        question: Customer question string.
        tenant_id: Server-verified tenant ID.
        knowledge_base_id: Optional knowledge base ID.
        client: Optional QdrantClient instance.
        collection_name: Optional Qdrant collection override.

    Returns:
        RAGChatResponse containing answer, sources, and retrieval diagnostics.
    """
    total_start = time.monotonic()
    tenant_str = str(tenant_id)
    kb_str = str(knowledge_base_id) if knowledge_base_id else None

    # Step 1: Validate and normalize question
    normalized_query = process_query(question)

    # Step 2 & 3 & 4 & 5: Hybrid Retrieval (Dense + Sparse BM25 + RRF)
    hybrid_res = retrieve_hybrid(
        tenant_id=tenant_str,
        query=normalized_query,
        knowledge_base_id=kb_str,
        client=client,
        collection_name=collection_name,
    )
    logger.info(
        "[Diagnostic] Chunks received from hybrid retrieval: %d (dense: %d, sparse: %d, fused: %d) for query '%s' [tenant: %s]",
        len(hybrid_res.fused_chunks),
        len(hybrid_res.dense_chunks),
        len(hybrid_res.sparse_chunks),
        len(hybrid_res.fused_chunks),
        normalized_query,
        tenant_str,
    )

    # Step 6: Cross-Encoder Reranking
    rerank_start = time.monotonic()
    reranked_chunks, rerank_success = rerank_chunks(
        query=normalized_query,
        candidates=hybrid_res.fused_chunks,
    )
    rerank_latency_ms = (time.monotonic() - rerank_start) * 1000.0
    logger.info(
        "[Diagnostic] Chunks received after reranking: %d (reranker_applied=%s, latency=%.2f ms)",
        len(reranked_chunks),
        rerank_success,
        rerank_latency_ms,
    )

    # Step 7: Context Processing Layer (Relevance filtering, Deduplication, Complementary info, Token budget)
    processed_ctx = process_context(
        candidates=reranked_chunks,
        question=normalized_query,
        expected_tenant_id=tenant_str,
    )

    # Step 8: LLM Answer Generation (Groq with Adaptive Response Length)
    llm_output = generate_answer(
        question=normalized_query,
        context=processed_ctx,
        conversation_history=conversation_history,
        response_mode=response_mode,
    )

    total_latency_ms = (time.monotonic() - total_start) * 1000.0

    # Step 9: Assemble Diagnostics Metadata
    metadata = RAGRetrievalMetadata(
        dense_candidates_count=len(hybrid_res.dense_chunks),
        sparse_candidates_count=len(hybrid_res.sparse_chunks),
        fused_candidates_count=len(hybrid_res.fused_chunks),
        final_context_chunks_count=len(processed_ctx.included_chunks),
        reranker_applied=rerank_success,
        reranker_fallback=not rerank_success,
        dense_latency_ms=round(hybrid_res.dense_latency_ms, 2),
        sparse_latency_ms=round(hybrid_res.sparse_latency_ms, 2),
        rerank_latency_ms=round(rerank_latency_ms, 2),
        llm_latency_ms=round(llm_output.latency_ms, 2),
        total_latency_ms=round(total_latency_ms, 2),
        llm_model=llm_output.llm_model,
        prompt_tokens=llm_output.prompt_tokens,
        completion_tokens=llm_output.completion_tokens,
        total_tokens=llm_output.total_tokens,
    )

    return RAGChatResponse(
        answer=llm_output.answer,
        sources=llm_output.sources,
        retrieval_metadata=metadata,
        request_id=str(uuid.uuid4()),
    )


def answer_question_debug(
    question: str,
    tenant_id: str | uuid.UUID,
    knowledge_base_id: Optional[str | uuid.UUID] = None,
    client: Optional[Any] = None,
    collection_name: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, str]]] = None,
    response_mode: Optional[str] = None,
) -> dict:
    """
    Execute the RAG pipeline and return granular stage-by-stage debug details.
    """
    total_start = time.monotonic()
    tenant_str = str(tenant_id)
    kb_str = str(knowledge_base_id) if knowledge_base_id else None

    normalized_query = process_query(question)

    hybrid_res = retrieve_hybrid(
        tenant_id=tenant_str,
        query=normalized_query,
        knowledge_base_id=kb_str,
        client=client,
        collection_name=collection_name,
    )
    logger.info(
        "[Diagnostic] Chunks received from hybrid retrieval: %d (dense: %d, sparse: %d, fused: %d) for query '%s' [tenant: %s]",
        len(hybrid_res.fused_chunks),
        len(hybrid_res.dense_chunks),
        len(hybrid_res.sparse_chunks),
        len(hybrid_res.fused_chunks),
        normalized_query,
        tenant_str,
    )

    rerank_start = time.monotonic()
    reranked_chunks, rerank_success = rerank_chunks(
        query=normalized_query,
        candidates=hybrid_res.fused_chunks,
    )
    rerank_latency_ms = (time.monotonic() - rerank_start) * 1000.0
    logger.info(
        "[Diagnostic] Chunks received after reranking: %d (reranker_applied=%s, latency=%.2f ms)",
        len(reranked_chunks),
        rerank_success,
        rerank_latency_ms,
    )

    processed_ctx = process_context(
        candidates=reranked_chunks,
        question=normalized_query,
        expected_tenant_id=tenant_str,
    )

    llm_output = generate_answer(
        question=normalized_query,
        context=processed_ctx,
        conversation_history=conversation_history,
        response_mode=response_mode,
    )

    total_latency_ms = (time.monotonic() - total_start) * 1000.0

    def _chunk_dict(c, extra: dict | None = None):
        d = {
            "chunk_id": str(getattr(c, "chunk_id", getattr(c, "point_id", ""))),
            "source_id": str(getattr(c, "source_id", "")),
            "source_name": getattr(c, "source_name", "Document"),
            "source_type": getattr(c, "source_type", "txt"),
            "chunk_index": getattr(c, "chunk_index", 0),
            "page_number": getattr(c, "page_number", None),
            "text": getattr(c, "text", ""),
            "score": round(float(getattr(c, "score", 0.0)), 4) if getattr(c, "score", None) is not None else None,
        }
        if extra:
            d.update(extra)
        return d

    dense_candidates = [_chunk_dict(c, {"dense_score": getattr(c, "score", None)}) for c in hybrid_res.dense_chunks]
    sparse_candidates = [_chunk_dict(c, {"sparse_score": getattr(c, "score", None)}) for c in hybrid_res.sparse_chunks]
    fused_candidates = [
        _chunk_dict(c, {
            "rrf_score": getattr(c, "rrf_score", None),
            "dense_rank": getattr(c, "dense_rank", None),
            "sparse_rank": getattr(c, "sparse_rank", None),
        })
        for c in hybrid_res.fused_chunks
    ]
    reranked_candidates = [
        _chunk_dict(c, {
            "reranker_score": getattr(c, "reranker_score", None),
            "is_fallback": getattr(c, "is_fallback", False),
        })
        for c in reranked_chunks
    ]

    return {
        "question": question,
        "normalized_query": normalized_query,
        "stages": {
            "dense": {
                "count": len(dense_candidates),
                "latency_ms": round(hybrid_res.dense_latency_ms, 2),
                "candidates": dense_candidates,
            },
            "sparse": {
                "count": len(sparse_candidates),
                "latency_ms": round(hybrid_res.sparse_latency_ms, 2),
                "candidates": sparse_candidates,
            },
            "fusion": {
                "count": len(fused_candidates),
                "latency_ms": round(hybrid_res.fusion_latency_ms, 2),
                "candidates": fused_candidates,
            },
            "rerank": {
                "applied": rerank_success,
                "latency_ms": round(rerank_latency_ms, 2),
                "candidates": reranked_candidates,
            },
            "context_processing": {
                "initial_count": len(reranked_chunks),
                "relevance_filtered_count": processed_ctx.relevance_filtered_count,
                "duplicates_removed_count": processed_ctx.duplicates_removed_count,
                "complementary_selected_count": processed_ctx.complementary_selected_count,
                "final_count": len(processed_ctx.included_chunks),
                "latency_ms": processed_ctx.context_processing_latency_ms,
                "metadata": processed_ctx.processing_metadata,
            },
            "context": {
                "included_chunks_count": len(processed_ctx.included_chunks),
                "total_characters": processed_ctx.total_characters,
                "estimated_tokens": processed_ctx.total_tokens,
                "truncated": processed_ctx.truncated,
                "context_text": processed_ctx.context_text,
            },
            "llm": {
                "model": llm_output.llm_model,
                "prompt_tokens": llm_output.prompt_tokens,
                "completion_tokens": llm_output.completion_tokens,
                "total_tokens": llm_output.total_tokens,
                "latency_ms": round(llm_output.latency_ms, 2),
                "answer": llm_output.answer,
            }
        },
        "answer": llm_output.answer,
        "sources": [s.model_dump() for s in llm_output.sources],
        "total_latency_ms": round(total_latency_ms, 2),
        "request_id": str(uuid.uuid4()),
    }

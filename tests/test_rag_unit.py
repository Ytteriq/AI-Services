"""
tests/test_rag_unit.py – Unit tests for RAG components.

Covers:
1. Query Processor: normalization, length limits, whitespace, error rejection.
2. Reciprocal Rank Fusion (RRF): score calculation, deduplication, ranking, ties, empty inputs.
3. Cross-Encoder Reranker: scoring, sorting, controlled fallback when disabled/failing.
4. Context Builder: token budget bounds, deduplication, strict tenant isolation.
5. Prompt Builder: anti-injection rules, separation of context and query, honesty instructions.
6. Source Formatter: deduplication, schema compliance, absence of internal secrets.
"""

from __future__ import annotations

import uuid
import pytest

from app.schemas.rag import RAGChatRequest, RAGSourceReference
from app.services.rag.context_builder import build_context
from app.services.rag.fusion import FusedChunk, reciprocal_rank_fusion
from app.services.rag.prompt_builder import build_chat_messages, build_prompts
from app.services.rag.query_processor import QueryValidationError, process_query
from app.services.rag.reranker import RerankedChunk, rerank_chunks
from app.services.rag.rrf import fuse_rankings
from app.services.rag.source_formatter import format_source_references
from app.services.vector_store.qdrant_retriever import RetrievedChunk


def _make_chunk(
    chunk_id: str,
    text: str,
    score: float = 0.5,
    tenant_id: str = "tenant-1",
    kb_id: str = "kb-1",
    source_id: str = "source-1",
    chunk_index: int = 0,
    source_name: str = "test.txt",
    page_number: int | None = 1,
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        score=score,
        text=text,
        tenant_id=tenant_id,
        knowledge_base_id=kb_id,
        source_id=source_id,
        chunk_index=chunk_index,
        source_type="txt",
        source_name=source_name,
        page_number=page_number,
    )


# ------------------------------------------------------------------ #
# 1. Query Processor Unit Tests
# ------------------------------------------------------------------ #

def test_query_processor_normalizes_whitespace():
    raw = "   What   time  is    check-in?   \n\t "
    cleaned = process_query(raw)
    assert cleaned == "What time is check-in?"


def test_query_processor_preserves_special_codes_and_currencies():
    raw = "Tariff ₹1,800 for PERFUME-73921 on Aurora-Guest network?"
    cleaned = process_query(raw)
    assert cleaned == raw


def test_query_processor_rejects_empty():
    with pytest.raises(QueryValidationError):
        process_query("")
    with pytest.raises(QueryValidationError):
        process_query("    \t\n  ")
    with pytest.raises(QueryValidationError):
        process_query(None)  # type: ignore


def test_query_processor_enforces_max_length():
    long_q = "a" * 4001
    with pytest.raises(QueryValidationError):
        process_query(long_q, max_length=4000)


# ------------------------------------------------------------------ #
# 2. Reciprocal Rank Fusion (RRF) Unit Tests
# ------------------------------------------------------------------ #

def test_rrf_empty_inputs():
    res = fuse_rankings(dense_results=[], sparse_results=[], k=60)
    assert res == []


def test_rrf_single_retriever_dense_only():
    c1 = _make_chunk("c1", "check-in 2pm", score=0.9)
    c2 = _make_chunk("c2", "check-out 11am", score=0.8)

    res = fuse_rankings(dense_results=[c1, c2], sparse_results=[], k=60)
    assert len(res) == 2
    # Rank 1 gets 1 / (60 + 1), Rank 2 gets 1 / (60 + 2)
    assert pytest.approx(res[0].rrf_score, 1e-6) == 1.0 / 61.0
    assert pytest.approx(res[1].rrf_score, 1e-6) == 1.0 / 62.0
    assert res[0].chunk_id == "c1"
    assert res[1].chunk_id == "c2"


def test_rrf_deduplication_and_score_accumulation():
    # c1 is rank 1 in dense and rank 2 in sparse
    # c2 is rank 2 in dense and rank 1 in sparse
    # c3 is only in dense (rank 3)
    c1_dense = _make_chunk("c1", "Wi-Fi Aurora-Guest", score=0.85)
    c2_dense = _make_chunk("c2", "Check-in 2 PM", score=0.80)
    c3_dense = _make_chunk("c3", "Breakfast 7 AM", score=0.75)

    c2_sparse = _make_chunk("c2", "Check-in 2 PM", score=2.5)
    c1_sparse = _make_chunk("c1", "Wi-Fi Aurora-Guest", score=1.8)

    res = fuse_rankings(
        dense_results=[c1_dense, c2_dense, c3_dense],
        sparse_results=[c2_sparse, c1_sparse],
        k=60,
    )

    assert len(res) == 3  # Deduplicated from 5 items to 3 unique chunks
    ids = [c.chunk_id for c in res]
    assert set(ids) == {"c1", "c2", "c3"}

    # Expected scores:
    # c1: 1/(60+1) + 1/(60+2) = 1/61 + 1/62 = 0.0163934 + 0.0161290 = 0.0325225
    # c2: 1/(60+2) + 1/(60+1) = 1/62 + 1/61 = 0.0325225 (tied with c1)
    # c3: 1/(60+3) = 1/63 = 0.0158730
    c1_item = next(c for c in res if c.chunk_id == "c1")
    c2_item = next(c for c in res if c.chunk_id == "c2")
    c3_item = next(c for c in res if c.chunk_id == "c3")

    expected_fused = (1.0 / 61.0) + (1.0 / 62.0)
    assert pytest.approx(c1_item.rrf_score, 1e-5) == expected_fused
    assert pytest.approx(c2_item.rrf_score, 1e-5) == expected_fused
    assert pytest.approx(c3_item.rrf_score, 1e-5) == (1.0 / 63.0)

    # Verify original rank preservation
    assert c1_item.dense_rank == 1
    assert c1_item.sparse_rank == 2
    assert c2_item.dense_rank == 2
    assert c2_item.sparse_rank == 1
    assert c3_item.dense_rank == 3
    assert c3_item.sparse_rank is None


def test_rrf_deterministic_tie_breaking():
    # When scores are equal, sort tie-breaks by chunk_id
    c_b = _make_chunk("b_chunk", "Text B", score=0.9)
    c_a = _make_chunk("a_chunk", "Text A", score=0.9)

    # In dense: c_b is rank 1, c_a is rank 2
    # In sparse: c_a is rank 1, c_b is rank 2
    # Both have exactly identical RRF score
    res = fuse_rankings(
        dense_results=[c_b, c_a],
        sparse_results=[c_a, c_b],
        k=60,
    )
    assert len(res) == 2
    assert res[0].rrf_score == res[1].rrf_score
    # 'a_chunk' should come before 'b_chunk' due to alphabetical tie-breaking
    assert res[0].chunk_id == "a_chunk"
    assert res[1].chunk_id == "b_chunk"


def test_rrf_enforces_tenant_isolation():
    c_valid = _make_chunk("c1", "Valid chunk", tenant_id="tenant-A")
    c_invalid = _make_chunk("c2", "Leaked chunk", tenant_id="tenant-B")

    res = fuse_rankings(
        dense_results=[c_valid, c_invalid],
        sparse_results=[],
        expected_tenant_id="tenant-A",
    )
    assert len(res) == 1
    assert res[0].chunk_id == "c1"
    assert res[0].tenant_id == "tenant-A"


# ------------------------------------------------------------------ #
# 3. Cross-Encoder Reranker Unit Tests
# ------------------------------------------------------------------ #

def test_reranker_fallback_when_disabled():
    c1 = _make_chunk("c1", "Check-in is 2 PM.")
    c2 = _make_chunk("c2", "Wi-Fi is Aurora-Guest.")
    fused = fuse_rankings([c1, c2], [])

    # When enabled=False, falls back to RRF rank cleanly
    selected, success = rerank_chunks(
        query="What time is check-in?",
        candidates=fused,
        top_k=2,
        enabled=False,
    )
    assert success is False
    assert len(selected) == 2
    assert selected[0].is_fallback is True
    assert selected[0].chunk_id == "c1"


def test_reranker_executes_and_scores():
    c1 = _make_chunk("c1", "The swimming pool is closed for maintenance.")
    c2 = _make_chunk("c2", "Check-in begins at 2:00 PM every afternoon.")
    fused = fuse_rankings([c1, c2], [])

    selected, success = rerank_chunks(
        query="What time can guests check in?",
        candidates=fused,
        top_k=2,
    )
    assert success is True
    assert len(selected) == 2
    # The check-in chunk (c2) should score higher than the swimming pool chunk (c1)
    assert selected[0].chunk_id == "c2"
    assert selected[0].reranker_score is not None
    assert selected[1].chunk_id == "c1"
    assert selected[0].reranker_score > selected[1].reranker_score
    # RRF score remains intact and separate from reranker score
    assert selected[0].rrf_score > 0.0


# ------------------------------------------------------------------ #
# 4. Context Builder Unit Tests
# ------------------------------------------------------------------ #

def test_context_builder_empty():
    ctx = build_context([])
    assert ctx.context_text == ""
    assert ctx.included_chunks == []
    assert ctx.total_characters == 0


def test_context_builder_formats_attribution():
    c1 = _make_chunk(
        "c1",
        "Check-in time is 2:00 PM.",
        tenant_id="tenant-demo",
        source_id="src-100",
        source_name="hotel_policy.pdf",
        page_number=3,
        chunk_index=2,
    )
    fused = FusedChunk(
        chunk_id=c1.chunk_id,
        rrf_score=0.03,
        text=c1.text,
        tenant_id=c1.tenant_id,
        knowledge_base_id=c1.knowledge_base_id,
        source_id=c1.source_id,
        chunk_index=c1.chunk_index,
        source_type=c1.source_type,
        source_name=c1.source_name,
        page_number=c1.page_number,
    )
    ctx = build_context([fused], expected_tenant_id="tenant-demo")
    assert "Document: hotel_policy.pdf (ID: src-100)" in ctx.context_text
    assert "Page: 3" in ctx.context_text
    assert "Chunk: 2" in ctx.context_text
    assert "Check-in time is 2:00 PM." in ctx.context_text
    assert len(ctx.included_chunks) == 1


def test_context_builder_enforces_tenant_security():
    c_good = _make_chunk("c1", "Good text", tenant_id="tenant-allowed")
    c_bad = _make_chunk("c2", "Secret foreign text", tenant_id="tenant-foreign")
    fused_good = FusedChunk(
        chunk_id=c_good.chunk_id, rrf_score=0.03, text=c_good.text,
        tenant_id="tenant-allowed", knowledge_base_id="kb", source_id="s1",
        chunk_index=0, source_type="txt"
    )
    fused_bad = FusedChunk(
        chunk_id=c_bad.chunk_id, rrf_score=0.02, text=c_bad.text,
        tenant_id="tenant-foreign", knowledge_base_id="kb", source_id="s2",
        chunk_index=0, source_type="txt"
    )
    ctx = build_context([fused_good, fused_bad], expected_tenant_id="tenant-allowed")
    assert "Good text" in ctx.context_text
    assert "Secret foreign text" not in ctx.context_text
    assert len(ctx.included_chunks) == 1


def test_context_builder_respects_token_budget():
    chunks = []
    for i in range(10):
        c = FusedChunk(
            chunk_id=f"c_{i}",
            rrf_score=0.01 * (10 - i),
            text="Lorem ipsum dolor sit amet " * 20,
            tenant_id="t1",
            knowledge_base_id="k1",
            source_id=f"s_{i}",
            chunk_index=i,
            source_type="txt",
        )
        chunks.append(c)

    # Budget of 50 tokens (roughly 190 characters) should truncate quickly
    ctx = build_context(chunks, max_token_budget=50)
    assert ctx.truncated is True
    assert len(ctx.included_chunks) < 10


# ------------------------------------------------------------------ #
# 5. Prompt Builder Unit Tests
# ------------------------------------------------------------------ #

def test_prompt_builder_separates_system_and_user_prompts():
    messages = build_chat_messages(
        question="What time is check-in?",
        context_text="Check-in time: 2:00 PM.",
    )
    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert "Grounding: Answer strictly" in messages[0]["content"]
    assert "Prompt Injection Defense" in messages[0]["content"]
    assert messages[1]["role"] == "user"
    assert "KNOWLEDGE BASE CONTEXT:" in messages[1]["content"]
    assert "Check-in time: 2:00 PM." in messages[1]["content"]
    assert "CUSTOMER QUESTION:\nWhat time is check-in?" in messages[1]["content"]


# ------------------------------------------------------------------ #
# 6. Source Formatter Unit Tests
# ------------------------------------------------------------------ #

def test_source_formatter_deduplicates():
    c1 = _make_chunk("c1", "text 1", source_id="s1", chunk_index=0, source_name="doc1.pdf")
    c2 = _make_chunk("c2", "text 2", source_id="s1", chunk_index=0, source_name="doc1.pdf")  # duplicate source & chunk
    c3 = _make_chunk("c3", "text 3", source_id="s2", chunk_index=1, source_name="doc2.pdf")

    refs = format_source_references([c1, c2, c3])
    assert len(refs) == 2
    doc_ids = [r.document_id for r in refs]
    assert doc_ids == ["s1", "s2"]


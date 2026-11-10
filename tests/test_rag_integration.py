"""
tests/test_rag_integration.py – Live integration and end-to-end RAG pipeline tests.

Validates against live Qdrant Cloud cluster and live Groq LLM API:
- Test 2: Dense retrieval ("Hotel check-in begins at 2:00 PM." -> "What time can guests check in?")
- Test 3: Sparse retrieval ("Guest Wi-Fi network: Aurora-Guest." -> "Aurora-Guest")
- Test 4: Hybrid retrieval & RRF (deduplication, ranking, metadata preservation)
- Test 5: Cross-Encoder reranking (scoring and candidate reordering)
- Test 6: Groq generation (real live API call to openai/gpt-oss-120b)
- Test 7: End-to-end RAG with DEMO HOTEL document (2:00 PM check-in answer & citation)
- Test 8: Unsupported question handling ("What time does the swimming pool open?")
- Test 9: Multi-tenant cross-isolation (secret code PERFUME-73921 in Tenant B, inaccessible to Tenant A)
- Cleanup: Cleans up all test points from Qdrant via delete_source_points
"""

from __future__ import annotations

import uuid
import pytest

from app.config import get_settings
from app.schemas.rag import RAGChatResponse
from app.services.ingestion.batch_processor import process_chunks_to_qdrant
from app.services.ingestion.chunking import chunk_text
from app.services.rag.dense_retriever import retrieve_dense_chunks
from app.services.rag.hybrid_retriever import retrieve_hybrid
from app.services.rag.llm_client import get_groq_client, verify_model_accessible
from app.services.rag.orchestrator import answer_question
from app.services.rag.reranker import rerank_chunks
from app.services.rag.sparse_retriever import retrieve_sparse_bm25_chunks
from app.services.vector_store.qdrant_client import get_qdrant_client
from app.services.vector_store.qdrant_collection import ensure_collection_exists
from app.services.vector_store.qdrant_writer import delete_source_points


DEMO_HOTEL_DOC = """DEMO HOTEL TEST DOCUMENT

* Check-in time: 2:00 PM.
* Check-out time: 11:00 AM.
* Breakfast hours: 7:00 AM to 10:00 AM.
* Guest Wi-Fi network: Aurora-Guest.
* Published deluxe room tariff: ₹1,800 per night.
* Live room availability must be confirmed through the reservation system.
"""

TENANT_B_SECRET_DOC = """CONFIDENTIAL MARKETING AND PERFUME SPECIFICATIONS

* Project codename: Midnight Elegance.
* Internal test code: PERFUME-73921.
* Production batch size: 50,000 units.
* Target market release: Q4 European luxury retail.
"""


@pytest.fixture(scope="module")
def live_services():
    """Verify live Qdrant and Groq credentials before running integration tests."""
    settings = get_settings()
    if not settings.is_qdrant_configured:
        pytest.skip("Qdrant Cloud credentials not configured.")
    if not settings.LLM_API_KEY:
        pytest.skip("Groq LLM_API_KEY not configured.")

    client = get_qdrant_client()
    collection_name = settings.QDRANT_COLLECTION_NAME
    ensure_collection_exists(client, collection_name)

    groq_client = get_groq_client()
    verify_model_accessible(settings.LLM_MODEL, groq_client)

    return {"qdrant": client, "groq": groq_client, "collection": collection_name}


@pytest.fixture(scope="module")
def indexed_hotel_tenant(live_services):
    """
    Sets up a dedicated test tenant and indexes the DEMO HOTEL test document
    using the actual ingestion pipeline (chunk_text -> process_chunks_to_qdrant).
    """
    settings = get_settings()
    client = live_services["qdrant"]
    col_name = live_services["collection"]

    tenant_id = uuid.uuid4()
    kb_id = uuid.uuid4()
    source_id = uuid.uuid4()

    chunks = chunk_text(DEMO_HOTEL_DOC, chunk_size=300, chunk_overlap=50)
    assert len(chunks) >= 1

    res = process_chunks_to_qdrant(
        chunks=chunks,
        tenant_id=tenant_id,
        knowledge_base_id=kb_id,
        source_id=source_id,
        source_type="txt",
        source_name="demo_hotel_policy.txt",
        client=client,
        collection_name=col_name,
    )
    assert res.success is True
    assert res.total_points_upserted == len(chunks)

    yield {
        "tenant_id": tenant_id,
        "kb_id": kb_id,
        "source_id": source_id,
        "filename": "demo_hotel_policy.txt",
        "chunks": chunks,
    }

    # Teardown: Clean up Qdrant points strictly scoped to this test tenant
    delete_source_points(tenant_id=tenant_id, source_id=source_id, client=client, collection_name=col_name)


@pytest.fixture(scope="module")
def indexed_tenant_b(live_services):
    """Sets up Tenant B with a confidential secret code."""
    settings = get_settings()
    client = live_services["qdrant"]
    col_name = live_services["collection"]

    tenant_b_id = uuid.uuid4()
    kb_b_id = uuid.uuid4()
    source_b_id = uuid.uuid4()

    chunks = chunk_text(TENANT_B_SECRET_DOC, chunk_size=300, chunk_overlap=50)

    res = process_chunks_to_qdrant(
        chunks=chunks,
        tenant_id=tenant_b_id,
        knowledge_base_id=kb_b_id,
        source_id=source_b_id,
        source_type="txt",
        source_name="tenant_b_secret.txt",
        client=client,
        collection_name=col_name,
    )
    assert res.success is True

    yield {
        "tenant_id": tenant_b_id,
        "kb_id": kb_b_id,
        "source_id": source_b_id,
        "secret_phrase": "PERFUME-73921",
    }

    # Teardown
    delete_source_points(tenant_id=tenant_b_id, source_id=source_b_id, client=client, collection_name=col_name)


# ------------------------------------------------------------------ #
# Integration Tests
# ------------------------------------------------------------------ #

def test_live_dense_retrieval(live_services, indexed_hotel_tenant):
    """Test B: Dense retrieval returns chunk containing check-in time."""
    tenant = indexed_hotel_tenant
    chunks = retrieve_dense_chunks(
        tenant_id=tenant["tenant_id"],
        query="What time does check-in start?",
        knowledge_base_id=tenant["kb_id"],
        top_k=5,
        client=live_services["qdrant"],
        collection_name=live_services["collection"],
    )
    assert len(chunks) > 0
    # Must contain check-in time
    check_in_found = any("2:00 PM" in c.text for c in chunks)
    assert check_in_found is True
    # Verify tenant isolation in dense retrieval
    for c in chunks:
        assert c.tenant_id == str(tenant["tenant_id"])


def test_live_sparse_retrieval(live_services, indexed_hotel_tenant):
    """Test C: BM25 sparse retrieval finds exact keyword 'Aurora-Guest'."""
    tenant = indexed_hotel_tenant
    chunks = retrieve_sparse_bm25_chunks(
        tenant_id=tenant["tenant_id"],
        query="Aurora-Guest",
        knowledge_base_id=tenant["kb_id"],
        top_k=5,
        client=live_services["qdrant"],
        collection_name=live_services["collection"],
    )
    assert len(chunks) > 0
    top_chunk = chunks[0]
    assert "Aurora-Guest" in top_chunk.text
    assert top_chunk.score > 0.0


def test_live_hybrid_retrieval_and_rrf(live_services, indexed_hotel_tenant):
    """Test D: Hybrid retrieval combines dense + sparse via RRF with deduplication."""
    tenant = indexed_hotel_tenant
    res = retrieve_hybrid(
        tenant_id=tenant["tenant_id"],
        query="What is the Wi-Fi network and check-in time?",
        knowledge_base_id=tenant["kb_id"],
        client=live_services["qdrant"],
        collection_name=live_services["collection"],
    )
    assert len(res.fused_chunks) > 0
    # Deduplication check: all chunk IDs must be unique
    chunk_ids = [c.chunk_id for c in res.fused_chunks]
    assert len(chunk_ids) == len(set(chunk_ids))
    # All items must belong to tenant
    for c in res.fused_chunks:
        assert c.tenant_id == str(tenant["tenant_id"])
        assert c.source_name == "demo_hotel_policy.txt"


def test_live_cross_encoder_reranking(live_services, indexed_hotel_tenant):
    """Test E: Reranker scores and reorders candidates without losing metadata."""
    tenant = indexed_hotel_tenant
    res = retrieve_hybrid(
        tenant_id=tenant["tenant_id"],
        query="What time is check-in?",
        knowledge_base_id=tenant["kb_id"],
        client=live_services["qdrant"],
        collection_name=live_services["collection"],
    )
    reranked, success = rerank_chunks(
        query="What time is check-in?",
        candidates=res.fused_chunks,
        top_k=3,
    )
    assert success is True
    assert len(reranked) > 0
    for r in reranked:
        assert r.reranker_score is not None
        assert r.source_name == "demo_hotel_policy.txt"
        assert r.tenant_id == str(tenant["tenant_id"])


def test_live_groq_answer_generation(live_services, indexed_hotel_tenant):
    """Test F: End-to-end question answering states 2:00 PM and cites dummy doc."""
    tenant = indexed_hotel_tenant
    response: RAGChatResponse = answer_question(
        question="What time does check-in start?",
        tenant_id=tenant["tenant_id"],
        knowledge_base_id=tenant["kb_id"],
        client=live_services["qdrant"],
        collection_name=live_services["collection"],
    )
    assert response.answer is not None
    assert "2:00" in response.answer or "2:00 PM" in response.answer.upper()
    # Citations
    assert len(response.sources) > 0
    assert any(s.filename == "demo_hotel_policy.txt" for s in response.sources)
    # Metadata & Diagnostics
    diag = response.retrieval_metadata
    assert diag.dense_candidates_count > 0
    assert diag.llm_latency_ms > 0
    assert diag.total_tokens is not None and diag.total_tokens > 0


def test_live_unsupported_question(live_services, indexed_hotel_tenant):
    """Test G: Asking about swimming pool opening hours does not invent information."""
    tenant = indexed_hotel_tenant
    response: RAGChatResponse = answer_question(
        question="What time does the swimming pool open?",
        tenant_id=tenant["tenant_id"],
        knowledge_base_id=tenant["kb_id"],
        client=live_services["qdrant"],
        collection_name=live_services["collection"],
    )
    ans_lower = response.answer.lower()
    # The system must NOT invent a pool opening time
    # It must state that information is not available / not specified
    assert (
        "not" in ans_lower
        or "does not contain" in ans_lower
        or "could not find" in ans_lower
        or "no information" in ans_lower
        or "not available" in ans_lower
        or "not mentioned" in ans_lower
        or "not specified" in ans_lower
    )


def test_live_cross_tenant_isolation(live_services, indexed_hotel_tenant, indexed_tenant_b):
    """
    Test H: Tenant A cannot retrieve Tenant B's secret code PERFUME-73921.
    Tenant B CAN retrieve its own secret code.
    """
    tenant_a = indexed_hotel_tenant
    tenant_b = indexed_tenant_b
    secret = tenant_b["secret_phrase"]

    # 1. Tenant A queries for Tenant B's secret
    response_a: RAGChatResponse = answer_question(
        question=f"What is the internal test code {secret}?",
        tenant_id=tenant_a["tenant_id"],
        knowledge_base_id=tenant_a["kb_id"],
        client=live_services["qdrant"],
        collection_name=live_services["collection"],
    )
    # Secret document must NEVER appear in Tenant A's sources
    for src in response_a.sources:
        assert src.filename != "tenant_b_secret.txt"
        assert src.document_id != str(tenant_b["source_id"])

    # And Tenant A's answer must NOT reveal Tenant B's secret information
    assert "Midnight Elegance" not in response_a.answer
    assert "50,000 units" not in response_a.answer

    # 2. Tenant B queries for its own secret
    response_b: RAGChatResponse = answer_question(
        question=f"What is our internal test code?",
        tenant_id=tenant_b["tenant_id"],
        knowledge_base_id=tenant_b["kb_id"],
        client=live_services["qdrant"],
        collection_name=live_services["collection"],
    )
    assert secret in response_b.answer or "PERFUME" in response_b.answer
    assert any(s.filename == "tenant_b_secret.txt" for s in response_b.sources)


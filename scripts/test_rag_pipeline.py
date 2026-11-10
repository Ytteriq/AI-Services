"""
scripts/test_rag_pipeline.py – Diagnostic & verification CLI for the complete RAG pipeline.

Executes tests against live Qdrant Cloud and Groq APIs:
- Test A: Ingestion of DEMO HOTEL document via process_chunks_to_qdrant.
- Test B: Dense retrieval ("What time does check-in start?").
- Test C: Sparse BM25 retrieval ("Aurora-Guest").
- Test D: Hybrid retrieval & RRF fusion (deduplication & score tracking).
- Test E: Cross-encoder reranking (ms-marco-MiniLM-L-6-v2).
- Test F: Groq answer generation with openai/gpt-oss-120b.
- Test G: Unsupported information handling ("What time does the swimming pool open?").
- Test H: Multi-tenant cross-isolation (Tenant A vs Tenant B secret code PERFUME-73921).
- Cleanup: Deletes test vectors from Qdrant.
"""

from __future__ import annotations

import os
import sys
import time
import uuid

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

if sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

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
from app.services.vector_store.qdrant_client import check_qdrant_health, get_qdrant_client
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

TENANT_B_SECRET_DOC = """CONFIDENTIAL MARKETING SPECIFICATIONS

* Project codename: Midnight Elegance.
* Internal test code: PERFUME-73921.
* Production batch size: 50,000 units.
"""


def main() -> int:
    print("=" * 75)
    print(" Complete Multi-Tenant RAG Pipeline Verification")
    print("=" * 75)

    settings = get_settings()

    # 1. Environment & Credentials Diagnostic (safe display)
    print("\n[Step 1] Inspecting Environment Configuration:")
    print(f"  - QDRANT_URL             : {settings.QDRANT_URL or 'MISSING'}")
    qdrant_key_status = f"Configured ({len(settings.QDRANT_API_KEY)} chars, hidden)" if settings.QDRANT_API_KEY else "MISSING"
    print(f"  - QDRANT_API_KEY         : {qdrant_key_status}")
    print(f"  - QDRANT_COLLECTION_NAME : {settings.QDRANT_COLLECTION_NAME}")
    print(f"  - EMBEDDING_MODEL        : {settings.EMBEDDING_MODEL} (dim={settings.EMBEDDING_DIMENSION})")
    print(f"  - LLM_PROVIDER           : {settings.LLM_PROVIDER}")
    print(f"  - LLM_MODEL              : {settings.LLM_MODEL}")
    llm_key_status = f"Configured ({len(settings.LLM_API_KEY)} chars, hidden)" if settings.LLM_API_KEY else "MISSING"
    print(f"  - LLM_API_KEY            : {llm_key_status}")
    print(f"  - RERANKER_MODEL         : {settings.RERANKER_MODEL}")

    if not settings.is_qdrant_configured:
        print("  [ERROR] Qdrant credentials missing in .env.")
        return 1
    if not settings.LLM_API_KEY:
        print("  [ERROR] LLM_API_KEY missing in .env.")
        return 1

    # 2. Check Qdrant Connection
    print("\n[Step 2] Testing Qdrant Cloud Connection:")
    health = check_qdrant_health()
    if not health.get("connected"):
        print(f"  [FAILED] Connection to Qdrant failed: {health.get('error')}")
        return 2
    print(f"  [OK] Connected. Total collections: {health.get('total_collections')}")

    client = get_qdrant_client()
    col_name = settings.QDRANT_COLLECTION_NAME
    ensure_collection_exists(client, col_name)

    # 3. Check Groq Model Accessibility
    print(f"\n[Step 3] Verifying Groq Model '{settings.LLM_MODEL}':")
    groq_client = get_groq_client()
    try:
        verify_model_accessible(settings.LLM_MODEL, groq_client)
        print(f"  [OK] Model '{settings.LLM_MODEL}' verified on Groq.")
    except Exception as exc:
        print(f"  [FAILED] Groq model check failed: {exc}")
        return 3

    # 4. Ingest Test Document for Dedicated Tenant
    tenant_a_id = uuid.uuid4()
    kb_a_id = uuid.uuid4()
    source_a_id = uuid.uuid4()

    tenant_b_id = uuid.uuid4()
    kb_b_id = uuid.uuid4()
    source_b_id = uuid.uuid4()

    print(f"\n[Step 4] Ingesting DEMO HOTEL Document for Tenant {tenant_a_id}...")
    chunks_a = chunk_text(DEMO_HOTEL_DOC, chunk_size=300, chunk_overlap=50)
    res_a = process_chunks_to_qdrant(
        chunks=chunks_a,
        tenant_id=tenant_a_id,
        knowledge_base_id=kb_a_id,
        source_id=source_a_id,
        source_type="txt",
        source_name="demo_hotel_policy.txt",
        client=client,
        collection_name=col_name,
    )
    print(f"  [OK] Ingested {res_a.total_points_upserted} points into Qdrant '{col_name}'.")

    # Ingest Tenant B Secret
    chunks_b = chunk_text(TENANT_B_SECRET_DOC, chunk_size=300, chunk_overlap=50)
    res_b = process_chunks_to_qdrant(
        chunks=chunks_b,
        tenant_id=tenant_b_id,
        knowledge_base_id=kb_b_id,
        source_id=source_b_id,
        source_type="txt",
        source_name="tenant_b_secret.txt",
        client=client,
        collection_name=col_name,
    )
    print(f"  [OK] Ingested Tenant B secret document.")

    try:
        # Test B: Dense Retrieval
        print("\n[Test B] Dense Vector Retrieval ('What time does check-in start?'):")
        dense_chunks = retrieve_dense_chunks(
            tenant_id=tenant_a_id,
            query="What time does check-in start?",
            knowledge_base_id=kb_a_id,
            top_k=3,
            client=client,
            collection_name=col_name,
        )
        print(f"  [OK] Retrieved {len(dense_chunks)} dense chunks. Top score: {dense_chunks[0].score:.4f}")
        assert any("2:00 PM" in c.text for c in dense_chunks), "Check-in time missing in dense results!"

        # Test C: Sparse BM25 Retrieval
        print("\n[Test C] Sparse BM25 Keyword Retrieval ('Aurora-Guest'):")
        sparse_chunks = retrieve_sparse_bm25_chunks(
            tenant_id=tenant_a_id,
            query="Aurora-Guest",
            knowledge_base_id=kb_a_id,
            top_k=3,
            client=client,
            collection_name=col_name,
        )
        print(f"  [OK] Retrieved {len(sparse_chunks)} sparse chunks. Top BM25 score: {sparse_chunks[0].score:.4f}")
        assert "Aurora-Guest" in sparse_chunks[0].text, "Aurora-Guest missing in sparse results!"

        # Test D: Hybrid Retrieval & RRF
        print("\n[Test D] Hybrid Retrieval & Reciprocal Rank Fusion (k=60):")
        hybrid_res = retrieve_hybrid(
            tenant_id=tenant_a_id,
            query="What is the Wi-Fi network and check-in time?",
            knowledge_base_id=kb_a_id,
            client=client,
            collection_name=col_name,
        )
        print(f"  [OK] Dense count: {len(hybrid_res.dense_chunks)}, Sparse count: {len(hybrid_res.sparse_chunks)}")
        print(f"  [OK] Fused unique candidates: {len(hybrid_res.fused_chunks)}")
        for i, c in enumerate(hybrid_res.fused_chunks, 1):
            print(f"    #{i} id={c.chunk_id[:8]}... RRF={c.rrf_score:.6f} dense_rank={c.dense_rank} sparse_rank={c.sparse_rank}")

        # Test E: Cross-Encoder Reranking
        print("\n[Test E] Cross-Encoder Reranking (ms-marco-MiniLM-L-6-v2):")
        reranked, rerank_ok = rerank_chunks(
            query="What time does check-in start?",
            candidates=hybrid_res.fused_chunks,
            top_k=3,
        )
        print(f"  [OK] Reranking succeeded: {rerank_ok}. Selected top {len(reranked)} chunks.")
        for i, r in enumerate(reranked, 1):
            print(f"    #{i} reranker_score={r.reranker_score:.4f} text_snippet={r.text[:60]!r}")

        # Test F: Groq Answer Generation
        print("\n[Test F] End-to-End Grounded Generation ('What time does check-in start?'):")
        t0 = time.monotonic()
        response_f: RAGChatResponse = answer_question(
            question="What time does check-in start?",
            tenant_id=tenant_a_id,
            knowledge_base_id=kb_a_id,
            client=client,
            collection_name=col_name,
        )
        latency = (time.monotonic() - t0) * 1000.0
        print(f"  [OK] Answer: {response_f.answer}")
        print(f"  - Sources cited: {[s.filename for s in response_f.sources]}")
        print(f"  - Latency: {latency:.1f}ms (LLM: {response_f.retrieval_metadata.llm_latency_ms:.1f}ms)")
        print(f"  - Tokens: prompt={response_f.retrieval_metadata.prompt_tokens}, completion={response_f.retrieval_metadata.completion_tokens}")
        assert "2:00" in response_f.answer, "Answer does not state 2:00 PM!"

        # Test G: Unsupported Question
        print("\n[Test G] Unsupported Information Query ('What time does the swimming pool open?'):")
        response_g: RAGChatResponse = answer_question(
            question="What time does the swimming pool open?",
            tenant_id=tenant_a_id,
            knowledge_base_id=kb_a_id,
            client=client,
            collection_name=col_name,
        )
        print(f"  [OK] Answer: {response_g.answer}")
        ans_lower = response_g.answer.lower()
        assert any(term in ans_lower for term in ["not", "could not find", "does not contain", "not available"]), \
            "System hallucinated an opening time!"

        # Test H: Tenant Isolation
        print("\n[Test H] Multi-Tenant Isolation (Tenant A queries Tenant B's secret code PERFUME-73921):")
        response_h: RAGChatResponse = answer_question(
            question="What is the internal test code PERFUME-73921?",
            tenant_id=tenant_a_id,
            knowledge_base_id=kb_a_id,
            client=client,
            collection_name=col_name,
        )
        print(f"  - Tenant A answer: {response_h.answer}")
        print(f"  - Tenant A sources: {[s.filename for s in response_h.sources]}")
        assert "Midnight Elegance" not in response_h.answer, "Leakage: Tenant A saw Tenant B secret!"
        assert not any(s.filename == "tenant_b_secret.txt" for s in response_h.sources), "Leakage: Tenant B cited!"
        print("  [OK] Tenant isolation verified: Tenant A cannot access Tenant B information.")

        # Verify Tenant B CAN retrieve its own information
        response_b: RAGChatResponse = answer_question(
            question="What is our internal test code?",
            tenant_id=tenant_b_id,
            knowledge_base_id=kb_b_id,
            client=client,
            collection_name=col_name,
        )
        print(f"  - Tenant B answer: {response_b.answer}")
        norm_b = response_b.answer.replace("\u2011", "-").replace("\u2013", "-").replace("\u2014", "-")
        assert "PERFUME-73921" in norm_b or ("73921" in norm_b and "PERFUME" in norm_b), "Tenant B failed to retrieve its own information!"
        print("  [OK] Tenant B successfully retrieved its own information.")

    finally:
        # Teardown: Clean up Qdrant points
        print("\n[Teardown] Cleaning up test vectors from Qdrant...")
        delete_source_points(tenant_id=tenant_a_id, source_id=source_a_id, client=client, collection_name=col_name)
        delete_source_points(tenant_id=tenant_b_id, source_id=source_b_id, client=client, collection_name=col_name)
        print("  [OK] Cleanup complete.")

    print("\n" + "=" * 75)
    print(" ALL RAG PIPELINE TESTS PASSED SUCCESSFULLY!")
    print("=" * 75)
    return 0


if __name__ == "__main__":
    sys.exit(main())


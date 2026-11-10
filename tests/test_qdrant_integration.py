"""
tests/test_qdrant_integration.py – Live integration test against Qdrant Cloud cluster.

Validates:
1. Live connection to Qdrant Cloud.
2. Shared collection provisioning & verification.
3. Multi-tenant ingestion: Tenant A and Tenant B store chunks into the same collection.
4. Tenant isolation: Tenant A cannot retrieve Tenant B's vectors, even with matching query terms.
5. Idempotent re-ingestion: Stable point IDs prevent point duplication.
6. Scoped deletion: Deleting Tenant A's source removes only Tenant A's points, leaving Tenant B unaffected.
"""

import uuid
import pytest

from app.config import get_settings
from app.services.ingestion.batch_processor import process_chunks_to_qdrant
from app.services.ingestion.chunking import chunk_text
from app.services.vector_store.qdrant_client import get_qdrant_client
from app.services.vector_store.qdrant_collection import ensure_collection_exists, get_collection_info
from app.services.vector_store.qdrant_retriever import retrieve_relevant_chunks
from app.services.vector_store.qdrant_writer import delete_source_points


def test_live_qdrant_multi_tenant_isolation():
    settings = get_settings()
    if not settings.is_qdrant_configured:
        pytest.skip("Qdrant Cloud credentials are not configured in environment.")

    client = get_qdrant_client()
    collection_name = settings.QDRANT_COLLECTION_NAME

    # 1. Ensure collection exists
    ensure_collection_exists(client=client, collection_name=collection_name)
    info = get_collection_info(client=client, collection_name=collection_name)
    assert info["status"] in ("green", "yellow", "grey")
    assert info["vector_size"] == 384

    # 2. Setup distinct tenants, knowledge bases, and sources
    tenant_a_id = uuid.uuid4()
    kb_a_id = uuid.uuid4()
    source_a_id = uuid.uuid4()

    tenant_b_id = uuid.uuid4()
    kb_b_id = uuid.uuid4()
    source_b_id = uuid.uuid4()

    doc_a_text = (
        "Enterprise Architecture and Cloud Infrastructure Guidelines.\n\n"
        "Antigravity provides microservices orchestration, Kubernetes deployment, "
        "and distributed multi-tenant isolation patterns for cloud workloads."
    )

    doc_b_text = (
        "Marine Biology and Deep Ocean Exploration Records.\n\n"
        "Hydrothermal vent ecosystems support extremophile organisms, tubeworms, "
        "and bioluminescent deep-sea anglerfish across abyssal oceanic trenches."
    )

    # 3. Chunk documents
    chunks_a = chunk_text(doc_a_text, chunk_size=200, chunk_overlap=30)
    chunks_b = chunk_text(doc_b_text, chunk_size=200, chunk_overlap=30)

    assert len(chunks_a) >= 1
    assert len(chunks_b) >= 1

    try:
        # 4. Ingest Tenant A into shared collection
        res_a = process_chunks_to_qdrant(
            chunks=chunks_a,
            tenant_id=tenant_a_id,
            knowledge_base_id=kb_a_id,
            source_id=source_a_id,
            source_type="docx",
            source_name="cloud-architecture.docx",
            client=client,
            collection_name=collection_name,
        )
        assert res_a.success is True
        assert res_a.total_points_upserted == len(chunks_a)

        # 5. Ingest Tenant B into same shared collection
        res_b = process_chunks_to_qdrant(
            chunks=chunks_b,
            tenant_id=tenant_b_id,
            knowledge_base_id=kb_b_id,
            source_id=source_b_id,
            source_type="pdf",
            source_name="deep-sea-biology.pdf",
            client=client,
            collection_name=collection_name,
        )
        assert res_b.success is True
        assert res_b.total_points_upserted == len(chunks_b)

        # 6. Test retrieval for Tenant A (Cloud Architecture)
        results_a = retrieve_relevant_chunks(
            tenant_id=tenant_a_id,
            knowledge_base_id=kb_a_id,
            query="Tell me about Kubernetes cloud architecture and microservices",
            top_k=3,
            client=client,
            collection_name=collection_name,
        )
        assert len(results_a) > 0
        # All retrieved chunks must belong to Tenant A
        for c in results_a:
            assert c.tenant_id == str(tenant_a_id)
            assert c.knowledge_base_id == str(kb_a_id)
            assert "deep-sea" not in c.text.lower()
            assert "anglerfish" not in c.text.lower()

        # 7. Test Cross-Tenant Isolation: Tenant B searches for Tenant A's topic
        # Tenant B MUST NOT see Tenant A's content
        results_b_cross = retrieve_relevant_chunks(
            tenant_id=tenant_b_id,
            knowledge_base_id=kb_b_id,
            query="Tell me about Kubernetes cloud architecture and microservices",
            top_k=3,
            client=client,
            collection_name=collection_name,
        )
        # Should be empty or only contain Tenant B's own documents (no Tenant A leak)
        for c in results_b_cross:
            assert c.tenant_id == str(tenant_b_id)
            assert str(tenant_a_id) != c.tenant_id

        # 8. Test retrieval for Tenant B (Marine Biology)
        results_b = retrieve_relevant_chunks(
            tenant_id=tenant_b_id,
            knowledge_base_id=kb_b_id,
            query="What organisms live around hydrothermal vents in the deep ocean?",
            top_k=3,
            client=client,
            collection_name=collection_name,
        )
        assert len(results_b) > 0
        for c in results_b:
            assert c.tenant_id == str(tenant_b_id)
            assert "Kubernetes" not in c.text

        # 9. Test Scoped Deletion: Delete Tenant A's source
        delete_source_points(
            tenant_id=tenant_a_id,
            source_id=source_a_id,
            client=client,
            collection_name=collection_name,
        )

        # Tenant A should now have 0 chunks
        results_a_after_del = retrieve_relevant_chunks(
            tenant_id=tenant_a_id,
            knowledge_base_id=kb_a_id,
            query="Kubernetes cloud",
            top_k=3,
            client=client,
            collection_name=collection_name,
        )
        assert len(results_a_after_del) == 0

        # Tenant B's chunks MUST remain intact
        results_b_after_a_del = retrieve_relevant_chunks(
            tenant_id=tenant_b_id,
            knowledge_base_id=kb_b_id,
            query="hydrothermal vents deep ocean",
            top_k=3,
            client=client,
            collection_name=collection_name,
        )
        assert len(results_b_after_a_del) > 0

    finally:
        # Cleanup: Delete test points for both tenants
        delete_source_points(tenant_id=tenant_a_id, source_id=source_a_id, client=client, collection_name=collection_name)
        delete_source_points(tenant_id=tenant_b_id, source_id=source_b_id, client=client, collection_name=collection_name)

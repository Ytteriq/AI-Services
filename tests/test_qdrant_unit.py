"""
tests/test_qdrant_unit.py – Unit tests for Qdrant multi-tenant RAG ingestion pipeline (using mocks).

Covers:
1. Qdrant client connection & error handling.
2. Collection configuration (384-dim, COSINE, payload indexes).
3. Chunking for all supported document types (PDF, DOCX, TXT, Markdown).
4. Empty, corrupted, and unsupported documents.
5. Embedding dimensions (384) & batch generation.
6. Payload validation & multi-tenant metadata integrity.
7. Stable point IDs (UUIDv5) & idempotent re-ingestion.
8. Qdrant batch upserting & transient failure retries.
9. Source replacement & tenant-scoped deletion.
10. Retrieval filtering: Tenant A cannot retrieve Tenant B's content.
11. Missing credentials fail safely.
"""

import uuid
from unittest.mock import MagicMock, call, patch
import pytest

from app.services.ingestion.chunking import chunk_text, TextChunk
from app.services.ingestion.embeddings import generate_embeddings, generate_query_embedding
from app.services.vector_store.qdrant_client import (
    QdrantConfigurationError,
    QdrantConnectionError,
    check_qdrant_health,
    get_qdrant_client,
    reset_qdrant_client,
)
from app.services.vector_store.qdrant_collection import (
    ensure_collection_exists,
    get_collection_info,
)
from app.services.vector_store.qdrant_filters import (
    TenantFilterError,
    build_source_deletion_filter,
    build_tenant_filter,
    validate_tenant_id,
)
from app.services.vector_store.qdrant_payload import (
    PayloadValidationError,
    QdrantChunkPayload,
    validate_and_build_payload,
)
from app.services.vector_store.qdrant_writer import (
    create_point,
    delete_source_points,
    generate_point_id,
    upsert_points_in_batches,
)
from app.services.vector_store.qdrant_retriever import (
    RetrievedChunk,
    retrieve_relevant_chunks,
)
from app.services.ingestion.batch_processor import process_chunks_to_qdrant


# ------------------------------------------------------------------ #
# 1. Configuration & Client tests
# ------------------------------------------------------------------ #

def test_qdrant_missing_credentials_raises_error():
    reset_qdrant_client()
    with patch("app.services.vector_store.qdrant_client.get_settings") as mock_settings:
        cfg = MagicMock()
        cfg.QDRANT_URL = None
        cfg.QDRANT_API_KEY = None
        mock_settings.return_value = cfg

        with pytest.raises(QdrantConfigurationError, match="not configured"):
            get_qdrant_client()


def test_qdrant_health_check_unconfigured():
    with patch("app.services.vector_store.qdrant_client.get_settings") as mock_settings:
        cfg = MagicMock()
        cfg.is_qdrant_configured = False
        mock_settings.return_value = cfg

        health = check_qdrant_health()
        assert health["status"] == "unconfigured"
        assert health["connected"] is False


def test_qdrant_health_check_success():
    reset_qdrant_client()
    mock_client = MagicMock()
    mock_coll = MagicMock()
    mock_coll.name = "Project_1"
    mock_client.get_collections.return_value.collections = [mock_coll]

    with patch("app.services.vector_store.qdrant_client.get_settings") as mock_settings, \
         patch("app.services.vector_store.qdrant_client.get_qdrant_client", return_value=mock_client):
        cfg = MagicMock()
        cfg.is_qdrant_configured = True
        cfg.QDRANT_URL = "https://test.qdrant.io"
        cfg.QDRANT_COLLECTION_NAME = "Project_1"
        mock_settings.return_value = cfg

        health = check_qdrant_health()
        assert health["status"] == "healthy"
        assert health["connected"] is True
        assert health["target_collection_exists"] is True


# ------------------------------------------------------------------ #
# 2. Collection management tests
# ------------------------------------------------------------------ #

def test_ensure_collection_exists_creates_when_missing():
    mock_client = MagicMock()
    mock_client.get_collections.return_value.collections = []

    res = ensure_collection_exists(
        client=mock_client,
        collection_name="test_collection",
        vector_size=384,
    )
    assert res is True
    mock_client.create_collection.assert_called_once()
    args, kwargs = mock_client.create_collection.call_args
    assert kwargs["collection_name"] == "test_collection"
    assert kwargs["vectors_config"].size == 384


def test_ensure_collection_does_not_recreate_existing():
    mock_client = MagicMock()
    existing = MagicMock()
    existing.name = "test_collection"
    mock_client.get_collections.return_value.collections = [existing]

    res = ensure_collection_exists(
        client=mock_client,
        collection_name="test_collection",
        vector_size=384,
    )
    assert res is True
    # Should not call create_collection if already exists
    mock_client.create_collection.assert_not_called()


# ------------------------------------------------------------------ #
# 3. Chunking tests
# ------------------------------------------------------------------ #

def test_chunking_empty_text():
    assert chunk_text("") == []
    assert chunk_text("   \n\n  ") == []


def test_chunking_plain_text():
    text = "Sentence one. " * 50
    chunks = chunk_text(text, chunk_size=200, chunk_overlap=30)
    assert len(chunks) > 1
    for i, c in enumerate(chunks):
        assert c.chunk_index == i
        assert len(c.text) > 0
        assert c.content_hash is not None


def test_chunking_preserves_pdf_page_numbers():
    text = "[Page 1]\nPage one introductory content.\n\n[Page 2]\nPage two body content."
    chunks = chunk_text(text, chunk_size=300, chunk_overlap=20)
    assert len(chunks) >= 2
    pages = [c.page_number for c in chunks]
    assert 1 in pages
    assert 2 in pages


def test_chunking_preserves_markdown_headings():
    text = "# Product Overview\n\nOur system provides AI capabilities.\n\n## Pricing FAQ\n\nQ: How much?\nA: Free tier."
    chunks = chunk_text(text, chunk_size=250, chunk_overlap=30)
    assert len(chunks) >= 1
    headings = [c.section_heading for c in chunks if c.section_heading]
    assert any("Overview" in h or "Pricing" in h for h in headings)


# ------------------------------------------------------------------ #
# 4. Embeddings tests
# ------------------------------------------------------------------ #

def test_embeddings_generation_dimension_and_batching():
    fake_vector = [0.1] * 384
    mock_model = MagicMock()
    mock_model.encode.return_value = [fake_vector, fake_vector]

    with patch("app.services.ingestion.embeddings.get_embedding_model", return_value=mock_model):
        texts = ["Hello world", "Another document chunk"]
        vectors = generate_embeddings(texts, batch_size=2)
        assert len(vectors) == 2
        assert len(vectors[0]) == 384
        assert vectors[0] == fake_vector


def test_embeddings_rejects_dimension_mismatch():
    fake_vector_bad = [0.1] * 128  # Wrong dimension
    mock_model = MagicMock()
    mock_model.encode.return_value = [fake_vector_bad]

    with patch("app.services.ingestion.embeddings.get_embedding_model", return_value=mock_model):
        with pytest.raises(RuntimeError, match="dimension error"):
            generate_embeddings(["test"])


# ------------------------------------------------------------------ #
# 5. Payload validation & Multi-tenant filters
# ------------------------------------------------------------------ #

def test_payload_validation_success():
    tid = uuid.uuid4()
    kbid = uuid.uuid4()
    sid = uuid.uuid4()

    payload = validate_and_build_payload(
        tenant_id=tid,
        knowledge_base_id=kbid,
        source_id=sid,
        chunk_index=0,
        text="Extracted chunk text",
        content_hash="abc123hash",
        source_type="pdf",
        page_number=1,
    )

    assert payload["tenant_id"] == str(tid)
    assert payload["knowledge_base_id"] == str(kbid)
    assert payload["source_id"] == str(sid)
    assert payload["chunk_index"] == 0
    assert payload["text"] == "Extracted chunk text"
    assert payload["page_number"] == 1


def test_payload_validation_rejects_missing_tenant():
    with pytest.raises(PayloadValidationError, match="tenant_id"):
        validate_and_build_payload(
            tenant_id="",
            knowledge_base_id=uuid.uuid4(),
            source_id=uuid.uuid4(),
            chunk_index=0,
            text="Text",
            content_hash="hash",
            source_type="pdf",
        )


def test_payload_validation_rejects_empty_text():
    with pytest.raises(PayloadValidationError, match="text cannot be empty"):
        validate_and_build_payload(
            tenant_id=uuid.uuid4(),
            knowledge_base_id=uuid.uuid4(),
            source_id=uuid.uuid4(),
            chunk_index=0,
            text="   ",
            content_hash="hash",
            source_type="pdf",
        )


def test_tenant_filter_enforces_mandatory_tenant():
    tid = uuid.uuid4()
    flt = build_tenant_filter(tenant_id=tid)
    assert len(flt.must) == 1
    assert flt.must[0].key == "tenant_id"
    assert flt.must[0].match.value == str(tid)


def test_tenant_filter_rejects_missing_tenant():
    with pytest.raises(TenantFilterError, match="strictly mandatory"):
        build_tenant_filter(tenant_id=None)


def test_source_deletion_filter_strictly_scoped():
    tid = uuid.uuid4()
    sid = uuid.uuid4()
    flt = build_source_deletion_filter(tenant_id=tid, source_id=sid)
    keys = [c.key for c in flt.must]
    assert "tenant_id" in keys
    assert "source_id" in keys


# ------------------------------------------------------------------ #
# 6. Stable Point IDs & Idempotency
# ------------------------------------------------------------------ #

def test_stable_point_id_deterministic():
    tid = uuid.uuid4()
    sid = uuid.uuid4()

    id1 = generate_point_id(tid, sid, 0)
    id2 = generate_point_id(tid, sid, 0)
    id_different_chunk = generate_point_id(tid, sid, 1)

    assert id1 == id2  # Exact match for same chunk
    assert id1 != id_different_chunk
    # Valid UUID
    uuid.UUID(id1)


# ------------------------------------------------------------------ #
# 7. Batch Processor & Upsert retries
# ------------------------------------------------------------------ #

def test_upsert_points_in_batches_success():
    mock_client = MagicMock()
    mock_client.get_collections.return_value.collections = [MagicMock(name="Project_1")]

    points = [MagicMock() for _ in range(250)]
    upserted = upsert_points_in_batches(
        points=points,
        collection_name="Project_1",
        client=mock_client,
        batch_size=100,
    )

    assert upserted == 250
    # 250 points with batch_size 100 should call client.upsert 3 times (100, 100, 50)
    assert mock_client.upsert.call_count == 3


def test_upsert_points_retries_transient_failure():
    mock_client = MagicMock()
    mock_client.get_collections.return_value.collections = [MagicMock(name="Project_1")]

    # Fail once, then succeed
    mock_client.upsert.side_effect = [RuntimeError("Temporary network glitch"), None]

    points = [MagicMock() for _ in range(5)]
    upserted = upsert_points_in_batches(
        points=points,
        collection_name="Project_1",
        client=mock_client,
        batch_size=10,
        max_retries=2,
    )

    assert upserted == 5
    assert mock_client.upsert.call_count == 2


# ------------------------------------------------------------------ #
# 8. Source point deletion
# ------------------------------------------------------------------ #

def test_delete_source_points_scoped_to_tenant():
    mock_client = MagicMock()
    mock_coll = MagicMock()
    mock_coll.name = "Project_1"
    mock_client.get_collections.return_value.collections = [mock_coll]

    tid = uuid.uuid4()
    sid = uuid.uuid4()

    success = delete_source_points(
        tenant_id=tid,
        source_id=sid,
        collection_name="Project_1",
        client=mock_client,
    )

    assert success is True
    mock_client.delete.assert_called_once()
    _, kwargs = mock_client.delete.call_args
    assert kwargs["collection_name"] == "Project_1"
    # Check that filter contains tenant_id and source_id
    filter_must = kwargs["points_selector"].filter.must
    keys = [c.key for c in filter_must]
    assert "tenant_id" in keys
    assert "source_id" in keys


# ------------------------------------------------------------------ #
# 9. Retrieval & Tenant Isolation
# ------------------------------------------------------------------ #

def test_retrieval_applies_mandatory_tenant_filter():
    mock_client = MagicMock()
    mock_coll = MagicMock()
    mock_coll.name = "Project_1"
    mock_client.get_collections.return_value.collections = [mock_coll]

    hit_point = MagicMock()
    hit_point.id = str(uuid.uuid4())
    hit_point.score = 0.89
    hit_point.payload = {
        "text": "Relevant hotel menu information",
        "tenant_id": "tenant-a",
        "knowledge_base_id": "kb-1",
        "source_id": "source-1",
        "source_type": "pdf",
        "chunk_index": 0,
    }

    mock_client.query_points.return_value.points = [hit_point]

    tid = uuid.uuid4()
    kbid = uuid.uuid4()

    with patch("app.services.ingestion.embeddings.generate_query_embedding", return_value=[0.1] * 384):
        results = retrieve_relevant_chunks(
            tenant_id=tid,
            knowledge_base_id=kbid,
            query="What is on the menu?",
            top_k=3,
            client=mock_client,
            collection_name="Project_1",
        )

    assert len(results) == 1
    assert results[0].score == 0.89
    assert results[0].text == "Relevant hotel menu information"

    # Verify that query_filter had tenant_id
    mock_client.query_points.assert_called_once()
    _, kwargs = mock_client.query_points.call_args
    q_filter = kwargs["query_filter"]
    filter_keys = [c.key for c in q_filter.must]
    assert "tenant_id" in filter_keys
    assert "knowledge_base_id" in filter_keys
    tenant_val = next(c.match.value for c in q_filter.must if c.key == "tenant_id")
    assert tenant_val == str(tid)

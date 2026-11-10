"""
tests/test_chat_endpoint.py – Test FastAPI /api/v1/chat endpoints.

Covers:
1. 401 Unauthorized when missing Bearer token.
2. 422 Unprocessable Entity for empty question.
3. 200 OK with RAGChatResponse structure for valid authenticated request.
4. 403/404 when attempting to query a foreign tenant's knowledge base.
"""

from __future__ import annotations

import uuid
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.knowledge_base import KnowledgeBase
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.rag import RAGChatResponse, RAGRetrievalMetadata, RAGSourceReference
from tests.conftest import auth_headers


def _mock_rag_response() -> RAGChatResponse:
    return RAGChatResponse(
        answer="Check-in begins at 2:00 PM.",
        sources=[
            RAGSourceReference(
                document_id=str(uuid.uuid4()),
                filename="demo_hotel.txt",
                chunk_index=0,
                page_number=1,
                relevance_score=0.92,
            )
        ],
        retrieval_metadata=RAGRetrievalMetadata(
            dense_candidates_count=1,
            sparse_candidates_count=1,
            fused_candidates_count=1,
            final_context_chunks_count=1,
            dense_latency_ms=15.0,
            sparse_latency_ms=10.0,
            rerank_latency_ms=25.0,
            llm_latency_ms=300.0,
            total_latency_ms=350.0,
            llm_model="openai/gpt-oss-120b",
            prompt_tokens=150,
            completion_tokens=25,
            total_tokens=175,
        ),
        request_id=str(uuid.uuid4()),
    )


def test_chat_endpoint_requires_auth(client: TestClient):
    """Calling chat without Bearer token must return 401 or 403."""
    res = client.post("/api/v1/chat", json={"question": "What time is check-in?"})
    assert res.status_code in (401, 403)


def test_chat_endpoint_rejects_empty_question(
    client: TestClient,
    user_a: User,
    tenant_a: Tenant,
    membership_a,
):
    headers = auth_headers(user_a)
    res = client.post("/api/v1/chat", json={"question": "   "}, headers=headers)
    assert res.status_code == 422


def test_chat_endpoint_success(
    client: TestClient,
    user_a: User,
    tenant_a: Tenant,
    membership_a,
    kb_a: KnowledgeBase,
):
    headers = auth_headers(user_a)
    with patch("app.routes.chat.answer_question", return_value=_mock_rag_response()) as mock_ans:
        res = client.post(
            "/api/v1/chat",
            json={"question": "What time is check-in?", "knowledge_base_id": str(kb_a.id)},
            headers=headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["answer"] == "Check-in begins at 2:00 PM."
        assert len(data["sources"]) == 1
        assert data["sources"][0]["filename"] == "demo_hotel.txt"
        assert data["retrieval_metadata"]["llm_model"] == "openai/gpt-oss-120b"
        assert "request_id" in data
        mock_ans.assert_called_once()


def test_chat_endpoint_targeted_kb_success(
    client: TestClient,
    user_a: User,
    tenant_a: Tenant,
    membership_a,
    kb_a: KnowledgeBase,
):
    headers = auth_headers(user_a)
    with patch("app.routes.chat.answer_question", return_value=_mock_rag_response()) as mock_ans:
        res = client.post(
            f"/api/v1/knowledge-bases/{kb_a.id}/chat",
            json={"question": "What time is check-in?"},
            headers=headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["answer"] == "Check-in begins at 2:00 PM."
        mock_ans.assert_called_once()


def test_chat_endpoint_rejects_foreign_kb(
    client: TestClient,
    user_a: User,
    tenant_a: Tenant,
    membership_a,
    kb_b: KnowledgeBase,
):
    """User A cannot access Knowledge Base B belonging to Tenant B."""
    headers = auth_headers(user_a)
    res = client.post(
        f"/api/v1/knowledge-bases/{kb_b.id}/chat",
        json={"question": "What are Tenant B secrets?"},
        headers=headers,
    )
    assert res.status_code == 403

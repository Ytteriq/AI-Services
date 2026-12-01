"""
app/schemas/rag.py – Pydantic schemas for RAG requests, responses, and internal chunks.

Requirements:
- Request contains customer question.
- Strict tenant authorization via server-side session (not caller-supplied spoofed tenant).
- Structured internal representation for retrieved chunks (separate from public response).
- Public response contains answer, sources, retrieval metadata, and request_id.
- Never exposes secrets, private prompts, or credentials.
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, model_validator


class RAGChatRequest(BaseModel):
    """Customer chat request."""
    question: Optional[str] = Field(None, min_length=1, max_length=4000, description="Customer question")
    message: Optional[str] = Field(None, min_length=1, max_length=4000, description="Alias for question")
    knowledge_base_id: Optional[uuid.UUID] = Field(None, description="Optional target knowledge base ID")
    session_id: Optional[uuid.UUID] = Field(None, description="Optional conversation session ID")

    @model_validator(mode="after")
    def validate_question_or_message(self) -> "RAGChatRequest":
        q = (self.question or self.message or "").strip()
        if not q:
            raise ValueError("Either 'question' or 'message' must be provided and non-empty.")
        self.question = q
        return self

    @property
    def query_text(self) -> str:
        return self.question or self.message or ""


class RetrievedChunkData(BaseModel):
    """Internal structured representation of a retrieved chunk."""
    point_id: str
    tenant_id: str
    document_id: str  # source_id
    chunk_index: int
    text: str
    source_filename: Optional[str] = None
    source_url: Optional[str] = None
    page_number: Optional[int] = None
    dense_rank: Optional[int] = None
    dense_score: Optional[float] = None
    sparse_rank: Optional[int] = None
    sparse_score: Optional[float] = None
    rrf_score: Optional[float] = None
    reranker_score: Optional[float] = None


class RAGSourceReference(BaseModel):
    """Public attribution reference for a source document chunk."""
    document_id: str
    filename: Optional[str] = None
    source_type: Optional[str] = None
    chunk_index: Optional[int] = None
    page_number: Optional[int] = None
    relevance_score: Optional[float] = None
    snippet: Optional[str] = None


class RAGRetrievalMetadata(BaseModel):
    """Public performance and candidate count metadata."""
    dense_candidates_count: int = 0
    sparse_candidates_count: int = 0
    fused_candidates_count: int = 0
    final_context_chunks_count: int = 0
    reranker_applied: bool = True
    reranker_fallback: bool = False
    dense_latency_ms: float = 0.0
    sparse_latency_ms: float = 0.0
    rerank_latency_ms: float = 0.0
    llm_latency_ms: float = 0.0
    total_latency_ms: float = 0.0
    llm_model: str = ""
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None


class RAGChatResponse(BaseModel):
    """Public RAG chat response schema."""
    answer: str
    sources: List[RAGSourceReference] = Field(default_factory=list)
    retrieval_metadata: RAGRetrievalMetadata
    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    session_id: Optional[str] = None


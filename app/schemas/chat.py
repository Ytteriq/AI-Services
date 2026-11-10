"""app/schemas/chat.py – Request and response schemas for RAG chat endpoints."""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000, description="Customer question")
    knowledge_base_id: Optional[uuid.UUID] = Field(None, description="Optional target knowledge base ID")


class SourceReference(BaseModel):
    source_id: str
    source_name: Optional[str] = None
    source_type: Optional[str] = None
    page_number: Optional[int] = None
    source_url: Optional[str] = None
    chunk_id: Optional[str] = None
    relevance_score: Optional[float] = None


class ChatDiagnostics(BaseModel):
    dense_retrieval_count: int = 0
    dense_retrieval_ms: float = 0.0
    sparse_retrieval_count: int = 0
    sparse_retrieval_ms: float = 0.0
    rrf_fused_count: int = 0
    rrf_fusion_ms: float = 0.0
    reranked_count: int = 0
    rerank_ms: float = 0.0
    rerank_fallback_used: bool = False
    llm_latency_ms: float = 0.0
    total_latency_ms: float = 0.0
    llm_model: str = ""
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None


class ChatResponse(BaseModel):
    answer: str
    sources: List[SourceReference] = Field(default_factory=list)
    diagnostics: ChatDiagnostics


"""
app/schemas/conversation.py – Pydantic schemas for saved conversation sessions.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid
from pydantic import BaseModel, Field


class ConversationMessageItem(BaseModel):
    """Individual message in a conversation session."""
    id: str
    role: str = Field(..., description="'user' or 'assistant'")
    text: str = Field(..., description="Message text content")
    time: str = Field(..., description="Human-readable timestamp e.g. 10:15 AM")
    created_at: datetime
    sources: Optional[List[Dict[str, Any]]] = None
    latency_ms: Optional[int] = None


class ConversationSummary(BaseModel):
    """Summary of a saved conversation session for list view."""
    id: str
    title: str
    last_message: str
    query_count: int
    message_count: int
    updated_at: datetime
    created_at: datetime
    kb_name: str = "Hotel Information"
    origin_domain: Optional[str] = "Website Widget"
    visitor_id: Optional[str] = None
    messages: List[ConversationMessageItem] = Field(default_factory=list)


class ConversationDetailResponse(BaseModel):
    """Full detail of a saved conversation session."""
    id: str
    title: str
    kb_name: str
    origin_domain: Optional[str] = None
    visitor_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    messages: List[ConversationMessageItem] = Field(default_factory=list)


class ConversationListResponse(BaseModel):
    """List response for saved conversations."""
    items: List[ConversationSummary]
    total: int


class CreateConversationRequest(BaseModel):
    """Request to create a new conversation session."""
    title: Optional[str] = None
    origin_domain: Optional[str] = "Playground"
    knowledge_base_id: Optional[uuid.UUID] = None

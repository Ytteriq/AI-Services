"""app/schemas/widget.py – Pydantic models for embeddable widget and website integration."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Public Widget Configuration (consumed by the embeddable script)
# ---------------------------------------------------------------------------

class WidgetPublicConfigResponse(BaseModel):
    widget_key: str
    website_name: str
    chatbot_name: str
    business_name: str
    welcome_message: str
    primary_color: str
    chat_button_color: str
    position: str = "bottom-right"
    window_width: int = 380
    window_height: int = 600
    logo_url: Optional[str] = None
    avatar_url: Optional[str] = None
    show_sources: bool = True
    is_active: bool = True
    quota_exceeded: bool = False
    limit_message: Optional[str] = None


# ---------------------------------------------------------------------------
# Tenant Widget Settings (Dashboard configuration)
# ---------------------------------------------------------------------------

class WidgetSettingsUpdateRequest(BaseModel):
    website_name: Optional[str] = Field(None, min_length=1, max_length=255)
    website_url: Optional[str] = Field(None, min_length=1, max_length=1024)
    authorized_domains: Optional[List[str]] = None
    chatbot_name: Optional[str] = Field(None, min_length=1, max_length=255)
    business_name: Optional[str] = Field(None, min_length=1, max_length=255)
    welcome_message: Optional[str] = Field(None, min_length=1, max_length=2000)
    primary_color: Optional[str] = Field(None, min_length=4, max_length=32)
    chat_button_color: Optional[str] = Field(None, min_length=4, max_length=32)
    position: Optional[str] = Field(None, pattern="^(bottom-right|bottom-left)$")
    window_width: Optional[int] = Field(None, ge=300, le=800)
    window_height: Optional[int] = Field(None, ge=400, le=1000)
    logo_url: Optional[str] = None
    avatar_url: Optional[str] = None
    show_sources: Optional[bool] = None
    knowledge_base_id: Optional[uuid.UUID] = None
    is_active: Optional[bool] = None


class WidgetSettingsResponse(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    website_name: str
    website_url: str
    widget_key: str
    authorized_domains: List[str]
    chatbot_name: str
    business_name: str
    welcome_message: str
    primary_color: str
    chat_button_color: str
    position: str
    window_width: int
    window_height: int
    logo_url: Optional[str] = None
    avatar_url: Optional[str] = None
    show_sources: bool
    knowledge_base_id: Optional[uuid.UUID] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class WidgetKeyRegenerateResponse(BaseModel):
    widget_key: str
    message: str = "Widget key regenerated successfully."


# ---------------------------------------------------------------------------
# Visitor Chat Interaction
# ---------------------------------------------------------------------------

class WidgetChatRequest(BaseModel):
    widget_key: str = Field(..., min_length=8, description="Tenant public widget key")
    message: str = Field(..., min_length=1, max_length=2000, description="Visitor question")
    session_id: Optional[str] = Field(None, description="Optional visitor session UUID")
    visitor_id: Optional[str] = Field(None, description="Optional anonymous visitor token")
    request_id: Optional[str] = Field(
        None,
        max_length=128,
        description="Optional client idempotency key to prevent duplicate counting on retries",
    )


class WidgetSourceReference(BaseModel):
    title: Optional[str] = None
    url: Optional[str] = None
    snippet: Optional[str] = None


class WidgetChatResponse(BaseModel):
    session_id: str
    answer: str
    sources: List[WidgetSourceReference] = []
    latency_ms: Optional[int] = None


class WidgetMessageItem(BaseModel):
    id: str
    role: str
    content: str
    sources: Optional[List[Any]] = None
    created_at: datetime


class WidgetSessionHistoryResponse(BaseModel):
    session_id: str
    messages: List[WidgetMessageItem] = []


# ---------------------------------------------------------------------------
# Widget Analytics
# ---------------------------------------------------------------------------

class DailyWidgetMetric(BaseModel):
    date: str
    conversations: int
    questions: int


class TopQuestionItem(BaseModel):
    question: str
    count: int


class WidgetAnalyticsResponse(BaseModel):
    total_conversations: int
    total_questions: int
    avg_latency_ms: int
    activity_trend: List[DailyWidgetMetric] = []
    top_questions: List[TopQuestionItem] = []


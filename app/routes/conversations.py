"""
app/routes/conversations.py – Authenticated tenant endpoints for saved RAG conversations.

Features:
- Enforces strict tenant isolation via server-side session (current_tenant.id).
- Retrieves real visitor widget and playground chat sessions from PostgreSQL.
- Formats messages with timestamps, roles, citations, and query counts.
- Allows deleting conversations with cascade cleanup of messages.
"""

from __future__ import annotations

import logging
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import get_current_tenant, get_current_user
from app.models.tenant import Tenant
from app.models.user import User
from app.models.widget_config import WidgetConfig, WidgetMessage, WidgetSession
from app.security.sql_safety import build_safe_multi_column_search, validate_and_build_order_by
from app.schemas.conversation import (
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationMessageItem,
    ConversationSummary,
    CreateConversationRequest,
)
from app.services.widget_service import get_or_create_widget_config

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/conversations", tags=["conversations"])

ALLOWED_CONVERSATION_SORT_COLUMNS = {
    "last_active_at": WidgetSession.last_active_at,
    "updated_at": WidgetSession.last_active_at,
    "created_at": WidgetSession.created_at,
}


def _format_time(dt) -> str:
    if dt is None:
        return ""
    return dt.strftime("%I:%M %p").lstrip("0")


def _generate_title(messages: List[WidgetMessage], visitor_id: Optional[str]) -> str:
    """Generate a clean, descriptive title from the first user question or visitor attribution."""
    for m in messages:
        if m.role == "user" and m.content:
            first_q = m.content.strip()
            # Truncate cleanly
            if len(first_q) > 55:
                return first_q[:52].rstrip() + "..."
            return first_q
    if visitor_id:
        return f"Visitor {visitor_id[:12]}"
    return "New Conversation"


@router.get(
    "",
    response_model=ConversationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List all saved conversation sessions for the authenticated tenant",
)
def list_conversations(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: Optional[str] = Query(default=None, description="Search conversations by visitor ID or origin domain"),
    sort_by: str = Query(default="last_active_at", description="Sort column (allowlisted)"),
    order: str = Query(default="desc", description="Sort direction (asc/desc)"),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> ConversationListResponse:
    """
    List conversation sessions for current tenant with customer attribution.
    Enforces tenant isolation: sessions from foreign tenants are never returned.
    Protects against SQL injection via strict allowlist sorting and safe parameterization.
    """
    query = (
        db.query(WidgetSession)
        .filter(WidgetSession.tenant_id == current_tenant.id)
        .options(joinedload(WidgetSession.messages))
    )

    if isinstance(search, str) and search.strip():
        search_filter = build_safe_multi_column_search(
            [WidgetSession.visitor_id, WidgetSession.origin_domain],
            search,
        )
        if search_filter is not None:
            query = query.filter(search_filter)

    order_clause = validate_and_build_order_by(
        sort_by=sort_by,
        order=order,
        allowed_columns=ALLOWED_CONVERSATION_SORT_COLUMNS,
        default_column_key="last_active_at",
        default_order="desc",
    )
    query = query.order_by(order_clause)

    total = query.count()
    sessions = query.offset(offset).limit(limit).all()

    items: List[ConversationSummary] = []
    for s in sessions:
        msgs = sorted(s.messages, key=lambda m: m.created_at)
        title = _generate_title(msgs, s.visitor_id)
        last_msg = msgs[-1].content[:120] if msgs else "No messages yet."
        query_count = sum(1 for m in msgs if m.role == "user")

        formatted_messages = [
            ConversationMessageItem(
                id=str(m.id),
                role=m.role,
                text=m.content,
                time=_format_time(m.created_at),
                created_at=m.created_at,
                sources=m.sources if isinstance(m.sources, list) else None,
                latency_ms=m.latency_ms,
            )
            for m in msgs
        ]

        # KB partition name or source description
        origin_label = s.origin_domain or "Website Widget"
        if origin_label.lower() == "playground":
            kb_label = "Chat Playground"
        else:
            kb_label = f"Visitor • {origin_label}"

        items.append(
            ConversationSummary(
                id=str(s.id),
                title=title,
                last_message=last_msg,
                query_count=query_count,
                message_count=len(msgs),
                updated_at=s.last_active_at,
                created_at=s.created_at,
                kb_name=kb_label,
                origin_domain=s.origin_domain,
                visitor_id=s.visitor_id,
                messages=formatted_messages,
            )
        )

    return ConversationListResponse(items=items, total=total)


@router.get(
    "/{session_id}",
    response_model=ConversationDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get full conversation details and messages for a specific session",
)
def get_conversation_detail(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    """Retrieve full message history for a conversation session."""
    session_obj = (
        db.query(WidgetSession)
        .filter(
            WidgetSession.id == session_id,
            WidgetSession.tenant_id == current_tenant.id,
        )
        .options(joinedload(WidgetSession.messages))
        .first()
    )

    if not session_obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or does not belong to your tenant.",
        )

    msgs = sorted(session_obj.messages, key=lambda m: m.created_at)
    title = _generate_title(msgs, session_obj.visitor_id)

    formatted_messages = [
        ConversationMessageItem(
            id=str(m.id),
            role=m.role,
            text=m.content,
            time=_format_time(m.created_at),
            created_at=m.created_at,
            sources=m.sources if isinstance(m.sources, list) else None,
            latency_ms=m.latency_ms,
        )
        for m in msgs
    ]

    origin_label = session_obj.origin_domain or "Website Widget"
    kb_label = "Chat Playground" if origin_label.lower() == "playground" else f"Visitor • {origin_label}"

    return ConversationDetailResponse(
        id=str(session_obj.id),
        title=title,
        kb_name=kb_label,
        origin_domain=session_obj.origin_domain,
        visitor_id=session_obj.visitor_id,
        created_at=session_obj.created_at,
        updated_at=session_obj.last_active_at,
        messages=formatted_messages,
    )


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a conversation session and all its messages",
)
def delete_conversation(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Permanently delete a conversation session and its messages."""
    session_obj = (
        db.query(WidgetSession)
        .filter(
            WidgetSession.id == session_id,
            WidgetSession.tenant_id == current_tenant.id,
        )
        .first()
    )

    if not session_obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or does not belong to your tenant.",
        )

    db.delete(session_obj)
    db.commit()
    logger.info("Deleted conversation session %s for tenant %s", session_id, current_tenant.id)
    return {"message": "Conversation deleted successfully", "id": str(session_id)}


@router.post(
    "",
    response_model=ConversationSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new conversation session",
)
def create_conversation(
    payload: CreateConversationRequest,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> ConversationSummary:
    """Initialize a new conversation session for the tenant."""
    config = get_or_create_widget_config(db, current_tenant.id)
    session_id = uuid.uuid4()
    v_id = f"user_{current_user.email.split('@')[0]}"

    new_session = WidgetSession(
        id=session_id,
        tenant_id=current_tenant.id,
        widget_config_id=config.id,
        visitor_id=v_id,
        origin_domain=payload.origin_domain or "Playground",
    )
    db.add(new_session)
    db.commit()
    db.refresh(new_session)

    return ConversationSummary(
        id=str(new_session.id),
        title=payload.title or "New Conversation",
        last_message="No messages yet.",
        query_count=0,
        message_count=0,
        updated_at=new_session.last_active_at,
        created_at=new_session.created_at,
        kb_name="Chat Playground",
        origin_domain=new_session.origin_domain,
        visitor_id=new_session.visitor_id,
        messages=[],
    )

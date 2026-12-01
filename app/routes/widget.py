"""app/routes/widget.py – Public widget APIs and authenticated tenant widget management."""

from __future__ import annotations

import collections
import logging
import time
import uuid
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_tenant, get_current_user
from app.security.authorization import require_tenant_membership
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.widget import (
    WidgetAnalyticsResponse,
    WidgetChatRequest,
    WidgetChatResponse,
    WidgetKeyRegenerateResponse,
    WidgetMessageItem,
    WidgetPublicConfigResponse,
    WidgetSessionHistoryResponse,
    WidgetSettingsResponse,
    WidgetSettingsUpdateRequest,
    WidgetSourceReference,
)
from app.services.rag.orchestrator import answer_question
from app.services.usage_service import (
    get_assistant_reply_for_user_message,
    get_existing_message_by_request_id,
    is_tenant_quota_exceeded,
    reserve_message_quota_and_record_user_message,
)
from app.services.widget_service import (
    get_or_create_session,
    get_or_create_widget_config,
    get_session_messages,
    get_widget_analytics,
    get_widget_config_by_key,
    record_message,
    regenerate_widget_key,
    update_widget_settings,
    validate_domain_origin,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/widget", tags=["widget"])

# ---------------------------------------------------------------------------
# In-memory sliding window rate limiter for public widget chat
# ---------------------------------------------------------------------------
_RATE_LIMIT_MAX_REQUESTS = 30
_RATE_LIMIT_WINDOW_SECONDS = 60
_request_history: Dict[str, collections.deque] = collections.defaultdict(collections.deque)


def _check_rate_limit(client_identifier: str) -> bool:
    """Enforce maximum 30 requests per minute per IP / visitor."""
    now = time.monotonic()
    queue = _request_history[client_identifier]
    while queue and queue[0] <= now - _RATE_LIMIT_WINDOW_SECONDS:
        queue.popleft()
    if len(queue) >= _RATE_LIMIT_MAX_REQUESTS:
        return False
    queue.append(now)
    return True


_QUOTA_EXCEEDED_PUBLIC_MESSAGE = (
    "This chatbot has reached its monthly message limit. "
    "It will automatically resume when the monthly allowance resets."
)


def _extract_request_id(payload: WidgetChatRequest, request: Request) -> Optional[str]:
    """Safely extract client-provided idempotency/request ID from payload or HTTP headers."""
    if isinstance(payload.request_id, str) and payload.request_id.strip():
        return payload.request_id.strip()[:128]
    headers = getattr(request, "headers", None)
    if headers is not None and callable(getattr(headers, "get", None)):
        for header_name in ("Idempotency-Key", "X-Request-ID"):
            val = headers.get(header_name)
            if isinstance(val, str) and val.strip():
                return val.strip()[:128]
    return None


def _raise_quota_exceeded() -> None:
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=_QUOTA_EXCEEDED_PUBLIC_MESSAGE,
        headers={
            "X-Error-Code": "MONTHLY_QUOTA_EXCEEDED",
            "Access-Control-Expose-Headers": "X-Error-Code",
        },
    )


def _format_stored_sources(raw_sources: Optional[list]) -> List[WidgetSourceReference]:
    if not raw_sources or not isinstance(raw_sources, list):
        return []
    formatted: List[WidgetSourceReference] = []
    for item in raw_sources:
        if isinstance(item, dict):
            formatted.append(
                WidgetSourceReference(
                    title=item.get("title"),
                    url=item.get("url"),
                    snippet=item.get("snippet"),
                )
            )
    return formatted


# ---------------------------------------------------------------------------
# Public Widget Endpoints (consumed by embeddable script)
# ---------------------------------------------------------------------------

@router.get(
    "/config/{widget_key}",
    response_model=WidgetPublicConfigResponse,
    status_code=status.HTTP_200_OK,
    summary="Get public widget branding and configuration",
)
def get_public_widget_config(
    widget_key: str,
    request: Request,
    origin: Optional[str] = Header(None),
    referer: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> WidgetPublicConfigResponse:
    """
    Load public widget configuration for the specified widget key.
    Enforces origin verification against authorized domains.
    """
    config = get_widget_config_by_key(db, widget_key)
    if not config or not config.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Widget not found or inactive.",
        )

    # Domain authorization check
    if not validate_domain_origin(config.authorized_domains, origin=origin, referer=referer):
        logger.warning(
            "Unauthorized domain access attempt: widget_key=%s origin=%s referer=%s",
            widget_key,
            origin,
            referer,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This website domain is not authorized to embed this chatbot.",
        )

    quota_exceeded = is_tenant_quota_exceeded(db, config.tenant_id)

    return WidgetPublicConfigResponse(
        widget_key=config.widget_key,
        website_name=config.website_name,
        chatbot_name=config.chatbot_name,
        business_name=config.business_name,
        welcome_message=config.welcome_message,
        primary_color=config.primary_color,
        chat_button_color=config.chat_button_color,
        position=config.position,
        window_width=config.window_width,
        window_height=config.window_height,
        logo_url=config.logo_url,
        avatar_url=config.avatar_url,
        show_sources=config.show_sources,
        is_active=config.is_active,
        quota_exceeded=quota_exceeded,
        limit_message=_QUOTA_EXCEEDED_PUBLIC_MESSAGE if quota_exceeded else None,
    )


@router.post(
    "/chat",
    response_model=WidgetChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Chat with tenant knowledge base from embedded widget",
)
def widget_chat(
    payload: WidgetChatRequest,
    request: Request,
    origin: Optional[str] = Header(None),
    referer: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> WidgetChatResponse:
    """
    Execute tenant-isolated RAG retrieval and answer generation for a website visitor.
    Never trusts tenant IDs supplied by visitors: resolves strictly via validated widget_key.
    """
    # 1. Resolve and validate widget configuration
    config = get_widget_config_by_key(db, payload.widget_key)
    if not config or not config.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Widget not found or inactive.",
        )

    # 2. Origin domain verification
    if not validate_domain_origin(config.authorized_domains, origin=origin, referer=referer):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Website domain is not authorized for this widget key.",
        )

    # 3. Rate limiting
    client_ip = request.client.host if request.client else "anonymous"
    rate_key = f"{config.widget_key}:{client_ip}"
    if not _check_rate_limit(rate_key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait a moment before sending another message.",
        )

    clean_message = payload.message.strip()
    if not clean_message:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Message cannot be empty.",
        )

    clean_request_id = _extract_request_id(payload, request)

    # 4. Idempotent retry short-circuit (before quota check or session creation)
    if clean_request_id is not None:
        existing_user_msg = get_existing_message_by_request_id(
            db=db,
            tenant_id=config.tenant_id,
            request_id=clean_request_id,
        )
        if existing_user_msg is not None:
            existing_assistant = get_assistant_reply_for_user_message(db, existing_user_msg)
            if existing_assistant is not None:
                return WidgetChatResponse(
                    session_id=str(existing_user_msg.session_id),
                    answer=existing_assistant.content,
                    sources=_format_stored_sources(existing_assistant.sources)
                    if config.show_sources
                    else [],
                    latency_ms=existing_assistant.latency_ms,
                )

    # 5. Fast quota pre-check (avoids creating orphan visitor sessions when already exhausted)
    if is_tenant_quota_exceeded(db, config.tenant_id):
        logger.info("Rejected widget chat for tenant %s: monthly quota exhausted", config.tenant_id)
        _raise_quota_exceeded()

    # 6. Resolve or create anonymous visitor session
    session = get_or_create_session(
        db=db,
        widget_config=config,
        session_id_str=payload.session_id,
        visitor_id=payload.visitor_id,
        origin_domain=origin or referer,
        client_ip=client_ip,
    )

    # 7. Atomically reserve 1 message in current UTC billing period and record visitor message
    reservation = reserve_message_quota_and_record_user_message(
        db=db,
        tenant_id=config.tenant_id,
        session_id=session.id,
        user_message_content=clean_message,
        request_id=clean_request_id,
    )

    if not reservation.allowed:
        logger.info("Atomic quota check rejected widget chat for tenant %s", config.tenant_id)
        _raise_quota_exceeded()

    if reservation.is_duplicate and reservation.user_message is not None:
        existing_assistant = get_assistant_reply_for_user_message(db, reservation.user_message)
        if existing_assistant is not None:
            return WidgetChatResponse(
                session_id=str(reservation.user_message.session_id),
                answer=existing_assistant.content,
                sources=_format_stored_sources(existing_assistant.sources)
                if config.show_sources
                else [],
                latency_ms=existing_assistant.latency_ms,
            )

    current_user_msg_id = reservation.user_message.id if reservation.user_message else None

    # 7b. Fetch prior session messages for follow-up conversation context (excluding current message)
    all_session_msgs = get_session_messages(db=db, session_id=session.id, tenant_id=config.tenant_id)
    prior_msgs = [m for m in all_session_msgs if m.id != current_user_msg_id]
    conversation_history = [
        {"role": m.role, "content": m.content}
        for m in prior_msgs[-4:]
    ]

    # 8. Execute tenant-isolated RAG orchestrator with adaptive response length
    start_time = time.monotonic()
    try:
        rag_response = answer_question(
            question=clean_message,
            tenant_id=config.tenant_id,
            knowledge_base_id=config.knowledge_base_id,
            conversation_history=conversation_history,
        )
    except Exception as exc:
        logger.exception("Error executing RAG for widget %s: %s", config.widget_key, exc)
        fallback_msg = (
            "I apologize, but I encountered an error while processing your question. "
            "Please try again shortly."
        )
        return WidgetChatResponse(
            session_id=str(session.id),
            answer=fallback_msg,
            sources=[],
            latency_ms=int((time.monotonic() - start_time) * 1000),
        )

    elapsed_ms = int((time.monotonic() - start_time) * 1000)

    # 7. Format sources if tenant configuration permits
    formatted_sources: List[WidgetSourceReference] = []
    if config.show_sources and rag_response.sources:
        for s in rag_response.sources:
            title = getattr(s, "filename", None) or getattr(s, "title", None) or "Knowledge Source"
            url = getattr(s, "url", None) or getattr(s, "source_url", None)
            snippet = getattr(s, "snippet", None)
            formatted_sources.append(
                WidgetSourceReference(
                    title=title,
                    url=url,
                    snippet=snippet[:200] if snippet else None,
                )
            )

    # 8. Record assistant message
    record_message(
        db=db,
        session=session,
        role="assistant",
        content=rag_response.answer,
        sources=[s.model_dump() for s in formatted_sources] if formatted_sources else None,
        latency_ms=elapsed_ms,
    )

    return WidgetChatResponse(
        session_id=str(session.id),
        answer=rag_response.answer,
        sources=formatted_sources,
        latency_ms=elapsed_ms,
    )


@router.get(
    "/conversations/{session_id}",
    response_model=WidgetSessionHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get visitor conversation history for a session",
)
def get_widget_conversation_history(
    session_id: uuid.UUID,
    widget_key: str = Query(..., description="Tenant public widget key"),
    db: Session = Depends(get_db),
) -> WidgetSessionHistoryResponse:
    """Retrieve message history for an anonymous visitor session."""
    config = get_widget_config_by_key(db, widget_key)
    if not config:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Widget not found.",
        )

    messages = get_session_messages(
        db=db,
        session_id=session_id,
        tenant_id=config.tenant_id,
    )

    items = [
        WidgetMessageItem(
            id=str(m.id),
            role=m.role,
            content=m.content,
            sources=m.sources,
            created_at=m.created_at,
        )
        for m in messages
    ]

    return WidgetSessionHistoryResponse(
        session_id=str(session_id),
        messages=items,
    )


# ---------------------------------------------------------------------------
# Authenticated Tenant Endpoints (for NexusRAG Dashboard)
# ---------------------------------------------------------------------------

@router.get(
    "",
    response_model=WidgetSettingsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get or create tenant widget settings and installation key",
)
def get_or_create_tenant_widget(
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> WidgetSettingsResponse:
    """Get existing or create new widget configuration for the authenticated tenant."""
    config = get_or_create_widget_config(db, current_tenant.id)
    return WidgetSettingsResponse.model_validate(config)


@router.get(
    "/settings",
    response_model=WidgetSettingsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get tenant widget settings and installation key",
)
def get_tenant_widget_settings(
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> WidgetSettingsResponse:
    """Load or initialize widget configuration for the authenticated tenant."""
    config = get_or_create_widget_config(db, current_tenant.id)
    return WidgetSettingsResponse.model_validate(config)


@router.post(
    "/register",
    response_model=WidgetSettingsResponse,
    status_code=status.HTTP_200_OK,
    summary="Register or update website widget for tenant",
)
def register_tenant_widget(
    payload: WidgetSettingsUpdateRequest,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> WidgetSettingsResponse:
    """Register or update website configuration for the authenticated workspace."""
    require_tenant_membership(db, current_user, current_tenant.id)
    updated = update_widget_settings(db, current_tenant.id, payload)
    return WidgetSettingsResponse.model_validate(updated)


@router.put(
    "/settings",
    response_model=WidgetSettingsResponse,
    status_code=status.HTTP_200_OK,
    summary="Update tenant widget configuration and appearance",
)
def update_tenant_widget_settings(
    payload: WidgetSettingsUpdateRequest,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> WidgetSettingsResponse:
    """Save updated branding, website registration, and customization settings."""
    require_tenant_membership(db, current_user, current_tenant.id)
    updated = update_widget_settings(db, current_tenant.id, payload)
    return WidgetSettingsResponse.model_validate(updated)


@router.post(
    "/regenerate-key",
    response_model=WidgetKeyRegenerateResponse,
    status_code=status.HTTP_200_OK,
    summary="Regenerate public widget key",
)
def regenerate_tenant_widget_key(
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> WidgetKeyRegenerateResponse:
    """Generate a new public widget key, immediately invalidating the previous one."""
    require_tenant_membership(db, current_user, current_tenant.id)
    new_key = regenerate_widget_key(db, current_tenant.id)
    return WidgetKeyRegenerateResponse(widget_key=new_key)


@router.get(
    "/analytics",
    response_model=WidgetAnalyticsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get real usage analytics for tenant embeddable widget",
)
def get_tenant_widget_analytics(
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> WidgetAnalyticsResponse:
    """Retrieve actual conversation volume, question counts, and latency for tenant widget."""
    return get_widget_analytics(db, current_tenant.id)

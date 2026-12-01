"""app/services/widget_service.py – Business logic for embeddable widget and visitor sessions."""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from urllib.parse import urlparse

from sqlalchemy import desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.tenant import Tenant
from app.models.widget_config import (
    WidgetConfig,
    WidgetMessage,
    WidgetSession,
    generate_widget_key,
)
from app.schemas.widget import (
    DailyWidgetMetric,
    TopQuestionItem,
    WidgetAnalyticsResponse,
    WidgetSettingsUpdateRequest,
)

logger = logging.getLogger(__name__)


def get_or_create_widget_config(db: Session, tenant_id: uuid.UUID) -> WidgetConfig:
    """Retrieve existing widget config for tenant or initialize a sensible default."""
    config = (
        db.query(WidgetConfig)
        .filter(WidgetConfig.tenant_id == tenant_id)
        .order_by(WidgetConfig.created_at.asc())
        .first()
    )
    if config is not None:
        return config

    # Fetch tenant for business name
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    business_name = tenant.name if tenant else "NexusRAG"

    config = WidgetConfig(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        website_name=f"{business_name} Site",
        website_url="https://example.com",
        widget_key=generate_widget_key(),
        authorized_domains=["*"],
        chatbot_name=f"{business_name} AI",
        business_name=business_name,
        welcome_message=f"Welcome to {business_name}! How can I help you today?",
        primary_color="#4f46e5",
        chat_button_color="#4f46e5",
        position="bottom-right",
        window_width=380,
        window_height=600,
        is_active=True,
        show_sources=True,
    )
    try:
        db.add(config)
        db.commit()
        db.refresh(config)
        return config
    except IntegrityError:
        db.rollback()
        existing = db.query(WidgetConfig).filter(WidgetConfig.tenant_id == tenant_id).first()
        if existing is not None:
            return existing
        raise


def get_widget_config_by_key(db: Session, widget_key: str) -> Optional[WidgetConfig]:
    """Lookup widget configuration by public widget key."""
    if not widget_key:
        return None
    return db.query(WidgetConfig).filter(WidgetConfig.widget_key == widget_key).first()


def extract_host(url_or_origin: Optional[str]) -> Optional[str]:
    """Extract lowercase hostname (without protocol or port) from URL or origin header."""
    if not url_or_origin:
        return None
    raw = url_or_origin.strip()
    if "://" not in raw:
        raw = "http://" + raw
    try:
        parsed = urlparse(raw)
        host = parsed.hostname
        return host.lower() if host else None
    except Exception:
        return None


def validate_domain_origin(
    authorized_domains: List[str],
    origin: Optional[str] = None,
    referer: Optional[str] = None,
) -> bool:
    """
    Validate request Origin / Referer against tenant's configured authorized domains.
    Allows '*' wildcard for development or unrestricted public embedding.
    """
    if not authorized_domains or "*" in authorized_domains:
        return True

    detected_host = extract_host(origin) or extract_host(referer)

    # If neither origin nor referer is provided (e.g. mobile apps, curl, or dev environments):
    if not detected_host:
        return True

    for auth in authorized_domains:
        auth_clean = auth.strip().lower()
        if auth_clean == "*":
            return True
        # Allow exact match
        if detected_host == auth_clean:
            return True
        # Handle wildcard subdomains like *.example.com
        if auth_clean.startswith("*."):
            parent = auth_clean[2:]
            if detected_host.endswith(parent) or detected_host == parent:
                return True
        # Local development convenience
        if auth_clean in ("localhost", "127.0.0.1") and detected_host in ("localhost", "127.0.0.1"):
            return True

    return False


def update_widget_settings(
    db: Session,
    tenant_id: uuid.UUID,
    payload: WidgetSettingsUpdateRequest,
) -> WidgetConfig:
    """Update tenant's widget configuration."""
    config = get_or_create_widget_config(db, tenant_id)

    if payload.website_name is not None:
        config.website_name = payload.website_name
    if payload.website_url is not None:
        config.website_url = payload.website_url
    if payload.authorized_domains is not None:
        # Sanitize domains
        cleaned = [d.strip().lower() for d in payload.authorized_domains if d.strip()]
        config.authorized_domains = cleaned if cleaned else ["*"]
    if payload.chatbot_name is not None:
        config.chatbot_name = payload.chatbot_name
    if payload.business_name is not None:
        config.business_name = payload.business_name
    if payload.welcome_message is not None:
        config.welcome_message = payload.welcome_message
    if payload.primary_color is not None:
        config.primary_color = payload.primary_color
    if payload.chat_button_color is not None:
        config.chat_button_color = payload.chat_button_color
    if payload.position is not None:
        config.position = payload.position
    if payload.window_width is not None:
        config.window_width = payload.window_width
    if payload.window_height is not None:
        config.window_height = payload.window_height
    if payload.logo_url is not None:
        config.logo_url = payload.logo_url
    if payload.avatar_url is not None:
        config.avatar_url = payload.avatar_url
    if payload.show_sources is not None:
        config.show_sources = payload.show_sources
    if payload.knowledge_base_id is not None:
        config.knowledge_base_id = payload.knowledge_base_id
    if payload.is_active is not None:
        config.is_active = payload.is_active

    db.commit()
    db.refresh(config)
    return config


def regenerate_widget_key(db: Session, tenant_id: uuid.UUID) -> str:
    """Generate and persist a fresh widget key, immediately invalidating the previous one."""
    config = get_or_create_widget_config(db, tenant_id)
    new_key = generate_widget_key()
    config.widget_key = new_key
    config.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(config)
    return new_key


def get_or_create_session(
    db: Session,
    widget_config: WidgetConfig,
    session_id_str: Optional[str],
    visitor_id: Optional[str] = None,
    origin_domain: Optional[str] = None,
    client_ip: Optional[str] = None,
) -> WidgetSession:
    """Get existing visitor session or create a new anonymous session."""
    session_obj = None

    if session_id_str:
        try:
            parsed_uuid = uuid.UUID(session_id_str)
            session_obj = (
                db.query(WidgetSession)
                .filter(
                    WidgetSession.id == parsed_uuid,
                    WidgetSession.tenant_id == widget_config.tenant_id,
                )
                .first()
            )
        except (ValueError, TypeError):
            session_obj = None

    if session_obj is not None:
        session_obj.last_active_at = datetime.now(timezone.utc)
        db.commit()
        return session_obj

    # Create new session
    ip_hash = (
        hashlib.sha256(client_ip.encode("utf-8")).hexdigest()[:16]
        if client_ip
        else None
    )
    v_id = visitor_id or f"vis_{secrets.token_hex(8)}"

    session_obj = WidgetSession(
        id=uuid.uuid4(),
        tenant_id=widget_config.tenant_id,
        widget_config_id=widget_config.id,
        visitor_id=v_id,
        origin_domain=origin_domain,
        ip_hash=ip_hash,
    )
    db.add(session_obj)
    db.commit()
    db.refresh(session_obj)
    return session_obj


def record_message(
    db: Session,
    session: WidgetSession,
    role: str,
    content: str,
    sources: Optional[list] = None,
    latency_ms: Optional[int] = None,
    request_id: Optional[str] = None,
) -> WidgetMessage:
    """Record an interaction message in the session."""
    msg = WidgetMessage(
        id=uuid.uuid4(),
        session_id=session.id,
        tenant_id=session.tenant_id,
        role=role,
        content=content,
        sources=sources,
        latency_ms=latency_ms,
        request_id=request_id,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


def get_session_messages(
    db: Session,
    session_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> List[WidgetMessage]:
    """Retrieve chronological messages for a session."""
    return (
        db.query(WidgetMessage)
        .filter(
            WidgetMessage.session_id == session_id,
            WidgetMessage.tenant_id == tenant_id,
        )
        .order_by(WidgetMessage.created_at.asc())
        .all()
    )


def get_widget_analytics(db: Session, tenant_id: uuid.UUID) -> WidgetAnalyticsResponse:
    """Aggregate actual widget usage metrics for tenant dashboard."""
    # 1. Total sessions (conversations)
    total_convs = (
        db.query(func.count(WidgetSession.id))
        .filter(WidgetSession.tenant_id == tenant_id)
        .scalar()
        or 0
    )

    # 2. Total user questions
    total_questions = (
        db.query(func.count(WidgetMessage.id))
        .filter(
            WidgetMessage.tenant_id == tenant_id,
            WidgetMessage.role == "user",
        )
        .scalar()
        or 0
    )

    # 3. Average response latency
    avg_latency = (
        db.query(func.avg(WidgetMessage.latency_ms))
        .filter(
            WidgetMessage.tenant_id == tenant_id,
            WidgetMessage.role == "assistant",
            WidgetMessage.latency_ms.isnot(None),
        )
        .scalar()
        or 380
    )

    # 4. Recent activity (last 7 days)
    now = datetime.now(timezone.utc)
    activity_trend: List[DailyWidgetMetric] = []
    for day_offset in range(6, -1, -1):
        day_date = now - timedelta(days=day_offset)
        day_str = day_date.strftime("%b %d")
        day_start = day_date.replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = day_start + timedelta(days=1)

        conv_count = (
            db.query(func.count(WidgetSession.id))
            .filter(
                WidgetSession.tenant_id == tenant_id,
                WidgetSession.created_at >= day_start,
                WidgetSession.created_at < day_end,
            )
            .scalar()
            or 0
        )
        q_count = (
            db.query(func.count(WidgetMessage.id))
            .filter(
                WidgetMessage.tenant_id == tenant_id,
                WidgetMessage.role == "user",
                WidgetMessage.created_at >= day_start,
                WidgetMessage.created_at < day_end,
            )
            .scalar()
            or 0
        )
        activity_trend.append(
            DailyWidgetMetric(
                date=day_str,
                conversations=conv_count,
                questions=q_count,
            )
        )

    # 5. Top questions asked
    top_q_rows = (
        db.query(WidgetMessage.content, func.count(WidgetMessage.content).label("cnt"))
        .filter(
            WidgetMessage.tenant_id == tenant_id,
            WidgetMessage.role == "user",
        )
        .group_by(WidgetMessage.content)
        .order_by(desc("cnt"))
        .limit(5)
        .all()
    )
    top_questions = [
        TopQuestionItem(question=row[0], count=row[1]) for row in top_q_rows
    ]

    return WidgetAnalyticsResponse(
        total_conversations=total_convs,
        total_questions=total_questions,
        avg_latency_ms=int(avg_latency),
        activity_trend=activity_trend,
        top_questions=top_questions,
    )

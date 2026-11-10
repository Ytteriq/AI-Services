"""app/routes/knowledge_bases.py – Knowledge base CRUD endpoints."""

from __future__ import annotations

import uuid
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_tenant, get_current_user
from app.models.knowledge_base import KnowledgeBase
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.knowledge_base import KnowledgeBaseCreate, KnowledgeBaseList, KnowledgeBaseResponse
from app.security.authorization import get_authorized_knowledge_base

logger = logging.getLogger(__name__)
router = APIRouter(tags=["knowledge-bases"])


@router.post(
    "/knowledge-bases",
    response_model=KnowledgeBaseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a knowledge base",
)
def create_knowledge_base(
    payload: KnowledgeBaseCreate,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Create a new knowledge base for the authenticated tenant."""
    kb = KnowledgeBase(
        id=uuid.uuid4(),
        tenant_id=current_tenant.id,
        name=payload.name,
        status="active",
    )
    db.add(kb)
    db.commit()
    db.refresh(kb)
    logger.info("Created knowledge base %s for tenant %s", kb.id, current_tenant.id)
    return kb


@router.get(
    "/knowledge-bases",
    response_model=KnowledgeBaseList,
    summary="List knowledge bases",
)
def list_knowledge_bases(
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """List all knowledge bases for the authenticated tenant."""
    kbs = (
        db.query(KnowledgeBase)
        .filter(
            KnowledgeBase.tenant_id == current_tenant.id,
            KnowledgeBase.status != "archived",
        )
        .order_by(KnowledgeBase.created_at.desc())
        .all()
    )
    return KnowledgeBaseList(items=kbs, total=len(kbs))


@router.get(
    "/knowledge-bases/{kb_id}",
    response_model=KnowledgeBaseResponse,
    summary="Get a knowledge base",
)
def get_knowledge_base(
    kb_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get a specific knowledge base by ID (requires tenant membership)."""
    return get_authorized_knowledge_base(db, current_user, kb_id)

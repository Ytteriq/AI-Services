"""
app/routes/chat.py – Chat endpoints powered by the multi-tenant RAG pipeline.

Requirements:
- Enforces JWT authentication (get_current_user).
- Resolves tenant via server-side authorization (get_current_tenant).
- Validates knowledge base membership (get_authorized_knowledge_base).
- Returns grounded answers, source references, and retrieval diagnostics.
"""

from __future__ import annotations

import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_tenant, get_current_user
from app.models.knowledge_base import KnowledgeBase
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.rag import RAGChatRequest, RAGChatResponse
from app.security.authorization import get_authorized_knowledge_base
from app.services.rag.orchestrator import answer_question, answer_question_debug
from app.services.rag.query_processor import QueryValidationError

logger = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])


@router.post(
    "/chat/debug",
    status_code=status.HTTP_200_OK,
    summary="Inspect stage-by-stage RAG retrieval and generation diagnostics",
)
def chat_debug(
    payload: RAGChatRequest,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    Execute RAG retrieval and return granular stage-by-stage diagnostics:
    Dense search, Sparse BM25, RRF fusion, Cross-encoder rerank, Context, LLM.
    """
    kb_id: Optional[uuid.UUID] = payload.knowledge_base_id
    if kb_id:
        get_authorized_knowledge_base(db, current_user, kb_id)

    try:
        debug_info = answer_question_debug(
            question=payload.query_text,
            tenant_id=current_tenant.id,
            knowledge_base_id=kb_id,
        )
        return debug_info
    except QueryValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except Exception as exc:
        logger.error("RAG debug execution error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while inspecting the RAG pipeline.",
        )


@router.post(
    "/chat",
    response_model=RAGChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Ask a question across the tenant's knowledge bases",
)
def chat_tenant(
    payload: RAGChatRequest,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> RAGChatResponse:
    """
    Execute RAG retrieval and answer generation for the authenticated tenant.
    Never trusts a client-supplied tenant ID.
    """
    kb_id: Optional[uuid.UUID] = payload.knowledge_base_id
    if kb_id:
        # Verify caller has authorized access to specified KB
        get_authorized_knowledge_base(db, current_user, kb_id)

    try:
        response = answer_question(
            question=payload.query_text,
            tenant_id=current_tenant.id,
            knowledge_base_id=kb_id,
        )
        return response
    except QueryValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except Exception as exc:
        logger.error("RAG pipeline execution error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while generating the answer. Please try again.",
        )


@router.post(
    "/knowledge-bases/{kb_id}/chat",
    response_model=RAGChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Ask a question targeted to a specific knowledge base",
)
def chat_knowledge_base(
    kb_id: uuid.UUID,
    payload: RAGChatRequest,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> RAGChatResponse:
    """
    Execute RAG retrieval targeted specifically to a single authorized knowledge base.
    """
    # Verify caller has authorized access to this specific KB
    kb: KnowledgeBase = get_authorized_knowledge_base(db, current_user, kb_id)

    try:
        response = answer_question(
            question=payload.query_text,
            tenant_id=current_tenant.id,
            knowledge_base_id=kb.id,
        )
        return response
    except QueryValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except Exception as exc:
        logger.error("RAG pipeline execution error for KB %s: %s", kb_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while generating the answer. Please try again.",
        )


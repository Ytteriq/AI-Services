"""
app/dependencies.py – Reusable FastAPI dependency injectors.
Provides authenticated user, DB session, and authorized tenant context.
"""

from __future__ import annotations

import uuid
import logging
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.tenant import Tenant
from app.models.user import User
from app.security.authentication import decode_access_token_payload, get_user_by_id
from app.security.authorization import get_authorized_knowledge_base, get_primary_tenant, require_tenant_membership
from app.services.session_service import is_session_family_active

logger = logging.getLogger(__name__)


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    """
    Extract and verify the HttpOnly access cookie JWT, confirm required claims,
    ensure the server-side session family is active (supports immediate logout
    and refresh-token reuse revocation), and return the authenticated User.
    """
    settings = get_settings()
    token = request.cookies.get(settings.ACCESS_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
        )

    payload = decode_access_token_payload(token, verify_exp=True)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        )

    user_id_str = payload.get("sub")
    family_id_str = payload.get("fid")
    session_id_str = payload.get("sid")
    if not user_id_str or not family_id_str or not session_id_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token session claims.",
        )

    try:
        user_id = uuid.UUID(str(user_id_str))
        family_id = uuid.UUID(str(family_id_str))
        uuid.UUID(str(session_id_str))
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed token identifier.",
        )

    if not is_session_family_active(db, user_id, family_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked or expired.",
        )

    user = get_user_by_id(db, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
        )

    return user


def get_current_tenant(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Tenant:
    """
    Return the primary active workspace for the current user.
    Raises HTTP 403 if the user does not belong to any active workspace.
    """
    tenant = get_primary_tenant(db, current_user)
    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of any active workspace. Please contact your workspace owner.",
        )
    return tenant


def require_kb_access():
    """
    Dependency factory verifying authenticated workspace membership for a KB path parameter (`kb_id`).
    Usage: kb: KnowledgeBase = Depends(require_kb_access())
    """
    from app.models.knowledge_base import KnowledgeBase

    def _inner(
        kb_id: uuid.UUID,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> KnowledgeBase:
        return get_authorized_knowledge_base(db, current_user, kb_id)

    return _inner

"""
app/dependencies.py – Reusable FastAPI dependency injectors.
Provides authenticated user, DB session, and authorized tenant context.
"""

from __future__ import annotations

import uuid
import logging
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.tenant import Tenant
from app.models.user import User
from app.security.authentication import decode_access_token, get_user_by_id
from app.security.authorization import get_authorized_knowledge_base, get_primary_tenant, require_tenant_membership

logger = logging.getLogger(__name__)

_bearer_scheme = HTTPBearer(auto_error=True)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    Decode the Bearer JWT and return the authenticated User.
    Raises HTTP 401 if the token is missing, invalid, or expired.
    """
    token = credentials.credentials
    user_id_str = decode_access_token(token)

    if user_id_str is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = uuid.UUID(user_id_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = get_user_by_id(db, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def get_current_tenant(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Tenant:
    """
    Return the primary active tenant for the current user.
    If the user belongs to multiple tenants, the owner/admin role is preferred.
    Raises HTTP 403 if the user has no active tenant.
    """
    tenant = get_primary_tenant(db, current_user)
    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of any active tenant. Please contact your administrator.",
        )
    return tenant


def require_kb_access(minimum_role: str = "member"):
    """
    Dependency factory that returns a function verifying KB ownership.
    Usage: kb: KnowledgeBase = Depends(require_kb_access("member"))
    The kb_id must be a path parameter named `kb_id`.
    """
    from app.models.knowledge_base import KnowledgeBase

    def _inner(
        kb_id: uuid.UUID,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> KnowledgeBase:
        return get_authorized_knowledge_base(db, current_user, kb_id, minimum_role)

    return _inner

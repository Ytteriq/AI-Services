"""
app/security/authorization.py – Tenant membership and permission checks.
All access decisions are based on server-side database state.
"""

from __future__ import annotations

import logging
import uuid
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.knowledge_base import KnowledgeBase
from app.models.tenant import Tenant
from app.models.tenant_membership import TenantMembership
from app.models.user import User

logger = logging.getLogger(__name__)

# Role hierarchy: higher index = more permissions
_ROLE_LEVELS = {"member": 0, "admin": 1, "owner": 2}


def _role_level(role: str) -> int:
    return _ROLE_LEVELS.get(role, -1)


def get_tenant_membership(
    db: Session,
    user: User,
    tenant_id: uuid.UUID,
) -> Optional[TenantMembership]:
    """Return the membership record if the user belongs to the tenant, else None."""
    return (
        db.query(TenantMembership)
        .filter(
            TenantMembership.user_id == user.id,
            TenantMembership.tenant_id == tenant_id,
        )
        .first()
    )


def require_tenant_membership(
    db: Session,
    user: User,
    tenant_id: uuid.UUID,
    minimum_role: str = "member",
) -> TenantMembership:
    """
    Assert that the user is a member of the tenant with at least the given role.
    Raises HTTP 403 if not.
    """
    membership = get_tenant_membership(db, user, tenant_id)
    if membership is None:
        logger.warning(
            "Authorization denied: user %s not a member of tenant %s",
            user.id,
            tenant_id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this tenant.",
        )
    if _role_level(membership.role) < _role_level(minimum_role):
        logger.warning(
            "Authorization denied: user %s role '%s' insufficient for tenant %s (requires '%s')",
            user.id,
            membership.role,
            tenant_id,
            minimum_role,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Insufficient permissions. Required role: {minimum_role}.",
        )
    return membership


def get_authorized_knowledge_base(
    db: Session,
    user: User,
    kb_id: uuid.UUID,
    minimum_role: str = "member",
) -> KnowledgeBase:
    """
    Load a KnowledgeBase, verify it exists, and verify the user has access.
    Raises HTTP 404 if not found, HTTP 403 if not authorized.
    """
    kb = db.query(KnowledgeBase).filter(KnowledgeBase.id == kb_id).first()
    if kb is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge base not found.",
        )
    # Verify user belongs to the tenant that owns this KB
    require_tenant_membership(db, user, kb.tenant_id, minimum_role)
    return kb


def get_user_tenants(db: Session, user: User) -> list[Tenant]:
    """Return all active tenants the user is a member of."""
    memberships = (
        db.query(TenantMembership)
        .filter(TenantMembership.user_id == user.id)
        .all()
    )
    tenant_ids = [m.tenant_id for m in memberships]
    if not tenant_ids:
        return []
    return (
        db.query(Tenant)
        .filter(Tenant.id.in_(tenant_ids), Tenant.status == "active")
        .all()
    )


def get_primary_tenant(db: Session, user: User) -> Optional[Tenant]:
    """
    Return the first active tenant the user belongs to with the highest role.
    Used when the caller hasn't specified a tenant and only belongs to one.
    """
    memberships = (
        db.query(TenantMembership)
        .filter(TenantMembership.user_id == user.id)
        .all()
    )
    if not memberships:
        return None
    # Sort by role level descending, pick the highest
    memberships.sort(key=lambda m: _role_level(m.role), reverse=True)
    tenant_id = memberships[0].tenant_id
    return db.query(Tenant).filter(Tenant.id == tenant_id, Tenant.status == "active").first()

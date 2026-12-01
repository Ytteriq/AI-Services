"""
app/security/authorization.py – Workspace membership and ownership verification.

Single-role permission model:
- All authenticated members of a workspace share equal workspace permissions
  (knowledge bases, documents, websites, chat playground, conversations, usage,
  widget configuration, and general workspace settings).
- Workspace ownership (`Tenant.owner_id`) is tracked separately from membership
  and is required strictly for owner-only operations (deleting a workspace or
  transferring ownership).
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


def get_tenant_membership(
    db: Session,
    user: User,
    tenant_id: uuid.UUID,
) -> Optional[TenantMembership]:
    """Return the membership record if the user belongs to the workspace, else None."""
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
) -> TenantMembership:
    """
    Assert that the authenticated user belongs to the requested workspace.
    Raises HTTP 403 if not a member.
    """
    membership = get_tenant_membership(db, user, tenant_id)
    if membership is None:
        logger.warning(
            "Authorization denied: user %s is not a member of workspace %s",
            user.id,
            tenant_id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this workspace.",
        )
    return membership


def require_workspace_owner(
    db: Session,
    user: User,
    tenant_id: uuid.UUID,
) -> Tenant:
    """
    Assert that the workspace exists, the user is a member, AND the user is the
    designated workspace owner (`Tenant.owner_id == user.id`).
    Raises HTTP 404 if workspace does not exist, or HTTP 403 if not the owner.
    """
    tenant = (
        db.query(Tenant)
        .filter(Tenant.id == tenant_id, Tenant.status == "active")
        .first()
    )
    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found.",
        )

    require_tenant_membership(db, user, tenant.id)

    if tenant.owner_id != user.id:
        logger.warning(
            "Ownership check denied: user %s is not owner of workspace %s (owner=%s)",
            user.id,
            tenant.id,
            tenant.owner_id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the workspace owner can perform this action.",
        )
    return tenant


def get_authorized_knowledge_base(
    db: Session,
    user: User,
    kb_id: uuid.UUID,
) -> KnowledgeBase:
    """
    Load a KnowledgeBase, verify it exists, and verify the user belongs to its workspace.
    Raises HTTP 404 if not found, HTTP 403 if not authorized.
    """
    kb = db.query(KnowledgeBase).filter(KnowledgeBase.id == kb_id).first()
    if kb is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge base not found.",
        )
    require_tenant_membership(db, user, kb.tenant_id)
    return kb


def get_user_tenants(db: Session, user: User) -> list[Tenant]:
    """Return all active workspaces the user belongs to."""
    memberships = (
        db.query(TenantMembership)
        .filter(TenantMembership.user_id == user.id)
        .order_by(TenantMembership.created_at.asc())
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
    Return the primary active workspace the user belongs to.
    Prefers workspaces owned by the user, otherwise the earliest joined active workspace.
    """
    memberships = (
        db.query(TenantMembership)
        .filter(TenantMembership.user_id == user.id)
        .order_by(TenantMembership.created_at.asc())
        .all()
    )
    if not memberships:
        return None

    tenant_ids = [m.tenant_id for m in memberships]
    active_tenants = (
        db.query(Tenant)
        .filter(Tenant.id.in_(tenant_ids), Tenant.status == "active")
        .all()
    )
    if not active_tenants:
        return None

    tenant_by_id = {t.id: t for t in active_tenants}
    for t in active_tenants:
        if t.owner_id == user.id:
            return t
    for m in memberships:
        if m.tenant_id in tenant_by_id:
            return tenant_by_id[m.tenant_id]
    return active_tenants[0]

"""
app/routes/auth.py – User registration, login, workspace creation, membership, and ownership endpoints.
"""

from __future__ import annotations

import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_tenant, get_current_user
from app.models.knowledge_base import KnowledgeBase
from app.models.tenant import Tenant
from app.models.tenant_membership import TenantMembership
from app.models.user import User
from app.schemas.ingestion import (
    AuthSessionResponse,
    CsrfTokenResponse,
    LogoutResponse,
    TenantCreateRequest,
    TenantUpdateRequest,
    TransferOwnershipRequest,
    UserLoginRequest,
    UserRegisterRequest,
    WorkspaceMemberInviteRequest,
    WorkspaceMemberResponse,
    WorkspaceMembersListResponse,
)
from app.security.authentication import (
    authenticate_user,
    create_access_token,
    decode_access_token_payload,
    get_user_by_email,
    get_user_by_id,
    register_user,
)
from app.security.authorization import (
    get_primary_tenant,
    get_tenant_membership,
    require_tenant_membership,
    require_workspace_owner,
)
from app.security.csrf import generate_csrf_token
from app.services.session_service import (
    RefreshTokenError,
    clear_auth_cookies,
    create_session,
    revoke_all_user_sessions,
    revoke_session_by_refresh_token,
    revoke_session_family,
    rotate_refresh_session,
    set_auth_cookies,
    set_csrf_cookie,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["auth"])


def _build_auth_payload(
    db: Session,
    user: User,
    *,
    csrf_token: Optional[str] = None,
) -> dict:
    """Serialize authenticated user and primary workspace without exposing raw tokens."""
    tenant = get_primary_tenant(db, user)
    tenant_data = None
    if tenant:
        tenant_data = {
            "id": str(tenant.id),
            "name": tenant.name,
            "slug": tenant.slug,
            "status": tenant.status,
            "is_owner": tenant.owner_id == user.id,
            "owner_id": str(tenant.owner_id) if tenant.owner_id else None,
        }

    payload = {
        "user": {
            "id": str(user.id),
            "email": user.email,
        },
        "tenant": tenant_data,
    }
    if csrf_token is not None:
        payload["csrf_token"] = csrf_token
    return payload


def _unauthorized_clearing_cookies(detail: str) -> JSONResponse:
    err = JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": detail},
    )
    clear_auth_cookies(err)
    return err


@router.get("/auth/csrf", response_model=CsrfTokenResponse)
def get_csrf_token(request: Request, response: Response):
    """Issue or return the double-submit CSRF cookie + header token."""
    settings = get_settings()
    csrf_token = request.cookies.get(settings.CSRF_COOKIE_NAME) or generate_csrf_token()
    set_csrf_cookie(response, csrf_token)
    return {"csrf_token": csrf_token}


@router.get("/auth/me", response_model=AuthSessionResponse)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return authenticated user profile and primary workspace details."""
    return _build_auth_payload(db, current_user)


@router.post(
    "/auth/register",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: UserRegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Register a new user, create initial session, and set HttpOnly auth cookies."""
    try:
        user = register_user(db, payload.email, payload.password)
        db.flush()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    session, refresh_token = create_session(db, user.id, request=request)
    db.commit()
    db.refresh(user)

    access_token = create_access_token(
        str(user.id),
        session_id=str(session.id),
        token_family_id=str(session.token_family_id),
    )
    csrf_token = generate_csrf_token()
    set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=csrf_token,
    )
    return _build_auth_payload(db, user, csrf_token=csrf_token)


@router.post("/auth/login", response_model=AuthSessionResponse)
def login(
    payload: UserLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Authenticate credentials, create session, and set HttpOnly auth cookies."""
    user = authenticate_user(db, payload.email, payload.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    session, refresh_token = create_session(db, user.id, request=request)
    db.commit()

    access_token = create_access_token(
        str(user.id),
        session_id=str(session.id),
        token_family_id=str(session.token_family_id),
    )
    csrf_token = generate_csrf_token()
    set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=csrf_token,
    )
    return _build_auth_payload(db, user, csrf_token=csrf_token)


@router.post("/auth/refresh", response_model=AuthSessionResponse)
def refresh_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Validate the HttpOnly refresh cookie, atomically rotate the refresh token,
    detect reuse attacks, and issue fresh HttpOnly access + refresh cookies.
    """
    settings = get_settings()
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if not raw_refresh:
        return _unauthorized_clearing_cookies("Missing refresh token.")

    try:
        user, new_session, new_refresh_token = rotate_refresh_session(
            db, raw_refresh, request=request
        )
    except RefreshTokenError as exc:
        return _unauthorized_clearing_cookies(str(exc))

    access_token = create_access_token(
        str(user.id),
        session_id=str(new_session.id),
        token_family_id=str(new_session.token_family_id),
    )
    csrf_token = generate_csrf_token()
    set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=new_refresh_token,
        csrf_token=csrf_token,
    )
    return _build_auth_payload(db, user, csrf_token=csrf_token)


@router.post("/auth/logout", response_model=LogoutResponse)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Revoke the current session family in PostgreSQL and clear auth cookies.
    Works even if the access JWT has already expired, using either the refresh
    cookie or the family claim in the signed access cookie.
    """
    settings = get_settings()
    revoked_family = None

    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if raw_refresh:
        revoked_family = revoke_session_by_refresh_token(
            db, raw_refresh, reason="logout"
        )

    if revoked_family is None:
        raw_access = request.cookies.get(settings.ACCESS_COOKIE_NAME)
        if raw_access:
            payload = decode_access_token_payload(raw_access, verify_exp=False)
            if payload and payload.get("fid"):
                try:
                    family_uuid = uuid.UUID(str(payload["fid"]))
                    revoke_session_family(db, family_uuid, reason="logout")
                except ValueError:
                    pass

    db.commit()
    clear_auth_cookies(response)
    return {"detail": "Logged out successfully."}


@router.post("/auth/logout-all", response_model=LogoutResponse)
def logout_all_sessions(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Revoke every active session for the authenticated user."""
    revoke_all_user_sessions(db, current_user.id, reason="logout_all")
    db.commit()
    clear_auth_cookies(response)
    return {"detail": "Logged out from all active sessions."}


@router.post("/tenants", status_code=status.HTTP_201_CREATED)
def create_tenant(
    payload: TenantCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new workspace, record the creator as its owner, and add membership."""
    if payload.slug:
        existing = db.query(Tenant).filter(Tenant.slug == payload.slug).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Slug '{payload.slug}' is already taken.",
            )

    tenant = Tenant(
        id=uuid.uuid4(),
        name=payload.name.strip(),
        slug=payload.slug,
        status="active",
        owner_id=current_user.id,
    )
    db.add(tenant)
    db.flush()

    membership = TenantMembership(
        tenant_id=tenant.id,
        user_id=current_user.id,
    )
    db.add(membership)

    default_kb = KnowledgeBase(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Default Knowledge Base",
        status="active",
    )
    db.add(default_kb)
    db.commit()

    return {
        "tenant_id": str(tenant.id),
        "name": tenant.name,
        "slug": tenant.slug,
        "status": tenant.status,
        "is_owner": True,
        "owner_id": str(current_user.id),
    }


@router.put("/tenants/current", status_code=status.HTTP_200_OK)
def update_current_workspace(
    payload: TenantUpdateRequest,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Update workspace settings (available to any authenticated workspace member)."""
    require_tenant_membership(db, current_user, current_tenant.id)
    current_tenant.name = payload.name.strip()
    db.commit()
    db.refresh(current_tenant)
    return {
        "id": str(current_tenant.id),
        "name": current_tenant.name,
        "slug": current_tenant.slug,
        "status": current_tenant.status,
        "is_owner": current_tenant.owner_id == current_user.id,
        "owner_id": str(current_tenant.owner_id) if current_tenant.owner_id else None,
    }


@router.get("/tenants/current/members", response_model=WorkspaceMembersListResponse)
def list_workspace_members(
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """List all users belonging to the authenticated workspace."""
    require_tenant_membership(db, current_user, current_tenant.id)
    rows = (
        db.query(TenantMembership, User)
        .join(User, TenantMembership.user_id == User.id)
        .filter(TenantMembership.tenant_id == current_tenant.id)
        .order_by(TenantMembership.created_at.asc())
        .all()
    )
    items = [
        WorkspaceMemberResponse(
            user_id=user.id,
            email=user.email,
            is_owner=(current_tenant.owner_id == user.id),
            joined_at=membership.created_at,
        )
        for membership, user in rows
    ]
    return WorkspaceMembersListResponse(
        items=items,
        total=len(items),
        owner_id=current_tenant.owner_id,
    )


@router.post(
    "/tenants/current/members",
    response_model=WorkspaceMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_workspace_member(
    payload: WorkspaceMemberInviteRequest,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Add an existing user to the current workspace with standard single-role workspace permissions."""
    require_tenant_membership(db, current_user, current_tenant.id)
    target_email = payload.email.strip().lower()
    target_user = get_user_by_email(db, target_email)
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No registered user found with that email address.",
        )

    existing = get_tenant_membership(db, target_user, current_tenant.id)
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this workspace.",
        )

    membership = TenantMembership(
        tenant_id=current_tenant.id,
        user_id=target_user.id,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)

    return WorkspaceMemberResponse(
        user_id=target_user.id,
        email=target_user.email,
        is_owner=(current_tenant.owner_id == target_user.id),
        joined_at=membership.created_at,
    )


@router.post("/tenants/{tenant_id}/transfer-ownership", status_code=status.HTTP_200_OK)
def transfer_workspace_ownership(
    tenant_id: uuid.UUID,
    payload: TransferOwnershipRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Transfer workspace ownership to another existing member of the workspace.
    Strictly restricted to the current workspace owner.
    """
    tenant = require_workspace_owner(db, current_user, tenant_id)

    new_owner: User | None = None
    if payload.new_owner_id is not None:
        new_owner = get_user_by_id(db, payload.new_owner_id)
    elif payload.new_owner_email:
        new_owner = get_user_by_email(db, payload.new_owner_email.strip().lower())
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Either new_owner_id or new_owner_email must be provided.",
        )

    if new_owner is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target user not found.",
        )

    # New owner must already belong to this workspace
    target_membership = get_tenant_membership(db, new_owner, tenant.id)
    if target_membership is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ownership can only be transferred to an existing member of this workspace.",
        )

    tenant.owner_id = new_owner.id
    db.commit()
    db.refresh(tenant)

    logger.info(
        "Workspace %s ownership transferred from %s to %s",
        tenant.id,
        current_user.id,
        new_owner.id,
    )
    return {
        "tenant_id": str(tenant.id),
        "owner_id": str(tenant.owner_id),
        "message": "Workspace ownership transferred successfully.",
    }


@router.delete("/tenants/{tenant_id}", status_code=status.HTTP_200_OK)
def delete_workspace(
    tenant_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Permanently delete a workspace.
    Strictly restricted to the workspace owner.
    """
    tenant = require_workspace_owner(db, current_user, tenant_id)
    deleted_name = tenant.name
    db.delete(tenant)
    db.commit()
    logger.info("Workspace %s (%s) deleted by owner %s", tenant_id, deleted_name, current_user.id)
    return {
        "id": str(tenant_id),
        "message": f"Workspace '{deleted_name}' deleted successfully.",
    }

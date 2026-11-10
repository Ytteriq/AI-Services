"""
app/routes/auth.py – User registration, login, and tenant creation endpoints.
"""

from __future__ import annotations

import uuid
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.tenant import Tenant
from app.models.tenant_membership import TenantMembership
from app.models.user import User
from app.schemas.ingestion import TenantCreateRequest, TokenResponse, UserLoginRequest, UserRegisterRequest
from app.security.authentication import authenticate_user, create_access_token, register_user
from app.security.authorization import get_primary_tenant, get_tenant_membership

logger = logging.getLogger(__name__)
router = APIRouter(tags=["auth"])


@router.get("/auth/me")
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return authenticated user profile and primary tenant details."""
    tenant = get_primary_tenant(db, current_user)
    tenant_data = None
    if tenant:
        membership = get_tenant_membership(db, current_user, tenant.id)
        role = membership.role if membership else "member"
        tenant_data = {
            "id": str(tenant.id),
            "name": tenant.name,
            "slug": tenant.slug,
            "status": tenant.status,
            "role": role,
        }

    return {
        "user": {
            "id": str(current_user.id),
            "email": current_user.email,
        },
        "tenant": tenant_data,
    }


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    """Register a new user and return a JWT token."""
    try:
        user = register_user(db, payload.email, payload.password)
        db.commit()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    token = create_access_token(str(user.id))
    return TokenResponse(access_token=token)


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)):
    """Authenticate with email and password; returns a JWT token."""
    user = authenticate_user(db, payload.email, payload.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    token = create_access_token(str(user.id))
    return TokenResponse(access_token=token)


@router.post("/tenants", status_code=status.HTTP_201_CREATED)
def create_tenant(
    payload: TenantCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new tenant and make the current user an owner."""
    # Check slug uniqueness
    if payload.slug:
        existing = db.query(Tenant).filter(Tenant.slug == payload.slug).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Slug '{payload.slug}' is already taken.",
            )

    tenant = Tenant(
        id=uuid.uuid4(),
        name=payload.name,
        slug=payload.slug,
        status="active",
    )
    db.add(tenant)
    db.flush()

    membership = TenantMembership(
        tenant_id=tenant.id,
        user_id=current_user.id,
        role="owner",
    )
    db.add(membership)
    db.commit()

    return {
        "tenant_id": str(tenant.id),
        "name": tenant.name,
        "slug": tenant.slug,
        "status": tenant.status,
        "role": "owner",
    }

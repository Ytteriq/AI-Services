"""app/routes/usage.py – Authenticated tenant endpoints for monthly message usage and limits."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_tenant, get_current_user
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.usage import (
    CurrentUsageResponse,
    UsageHistoryResponse,
    UsageLimitsResponse,
)
from app.services.usage_service import (
    get_current_usage_summary,
    get_usage_history,
    get_usage_limits,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/usage", tags=["usage"])


@router.get(
    "/current",
    response_model=CurrentUsageResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current UTC month message usage and warnings for the authenticated tenant",
)
def read_current_usage(
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> CurrentUsageResponse:
    """Return current UTC calendar month message usage, remaining allowance, and threshold warnings."""
    return get_current_usage_summary(db=db, tenant_id=current_tenant.id)


@router.get(
    "",
    response_model=CurrentUsageResponse,
    status_code=status.HTTP_200_OK,
    summary="Alias for current UTC month message usage",
)
def read_usage_summary(
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> CurrentUsageResponse:
    """Alias returning current UTC calendar month message usage."""
    return get_current_usage_summary(db=db, tenant_id=current_tenant.id)


@router.get(
    "/history",
    response_model=UsageHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get historical monthly message usage records for the authenticated tenant",
)
def read_usage_history(
    limit: int = Query(12, ge=1, le=60),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> UsageHistoryResponse:
    """Return preserved historical monthly usage records for the tenant."""
    return get_usage_history(
        db=db,
        tenant_id=current_tenant.id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/limits",
    response_model=UsageLimitsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current tenant plan tier, monthly limit, and next UTC reset date",
)
def read_usage_limits(
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
) -> UsageLimitsResponse:
    """Return the tenant's active plan tier, monthly allowance limit, and next reset date."""
    return get_usage_limits(db=db, tenant_id=current_tenant.id)

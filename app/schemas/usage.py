"""app/schemas/usage.py – Pydantic schemas for tenant monthly message usage and limits."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel


WarningLevel = Literal["none", "warning", "critical", "exceeded"]


class CurrentUsageResponse(BaseModel):
    tenant_id: uuid.UUID
    plan_tier: str
    billing_period: str
    period_start: datetime
    period_end: datetime
    next_reset_date: datetime
    messages_used: int
    monthly_limit: int
    remaining_messages: int
    usage_percentage: float
    is_limit_reached: bool
    warning_level: WarningLevel
    warning_threshold: Optional[int] = None
    warning_message: Optional[str] = None
    updated_at: Optional[datetime] = None


class MonthlyUsageHistoryItem(BaseModel):
    id: uuid.UUID
    billing_period: str
    period_start: datetime
    period_end: datetime
    messages_used: int
    monthly_limit: int
    remaining_messages: int
    usage_percentage: float
    is_limit_reached: bool
    created_at: datetime
    updated_at: datetime


class UsageHistoryResponse(BaseModel):
    items: List[MonthlyUsageHistoryItem]
    total: int
    plan_tier: str
    current_monthly_limit: int
    next_reset_date: datetime


class UsageLimitsResponse(BaseModel):
    tenant_id: uuid.UUID
    plan_tier: str
    monthly_limit: int
    billing_period: str
    period_start: datetime
    next_reset_date: datetime
    available_plans: Dict[str, Optional[int]]

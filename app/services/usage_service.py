"""
app/services/usage_service.py – Atomic, concurrency-safe monthly message usage tracking.

Design:
- Tracks billable visitor widget messages per tenant per UTC calendar month (YYYY-MM).
- Automatically initializes a new TenantMonthlyUsage record when a tenant enters a new UTC month.
- Uses dialect-safe ON CONFLICT DO NOTHING initialization + atomic conditional SQL UPDATE
  (`SET messages_used = messages_used + 1 WHERE messages_used < monthly_limit`) so concurrent
  requests can never exceed the tenant's allowance.
- Supports request-level idempotency via `(tenant_id, request_id)` unique constraint so retries
  are never double-counted.
"""

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from sqlalchemy import desc, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.tenant import Tenant
from app.models.usage import TenantMonthlyUsage
from app.models.widget_config import WidgetMessage
from app.schemas.usage import (
    CurrentUsageResponse,
    MonthlyUsageHistoryItem,
    UsageHistoryResponse,
    UsageLimitsResponse,
    WarningLevel,
)

logger = logging.getLogger(__name__)

# Lightweight per-tenant lock used ONLY for SQLite dialect in local/test environments
# where SQLite snapshots would otherwise raise 'database is locked' on read->write upgrades.
# PostgreSQL relies purely on MVCC row-level locking via atomic conditional UPDATE.
_SQLITE_LOCK_GUARD = threading.Lock()
_SQLITE_TENANT_LOCKS: Dict[str, threading.RLock] = {}


def _get_sqlite_tenant_lock(tenant_id: uuid.UUID) -> threading.RLock:
    key = str(tenant_id)
    with _SQLITE_LOCK_GUARD:
        lock = _SQLITE_TENANT_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _SQLITE_TENANT_LOCKS[key] = lock
        return lock


@dataclass(frozen=True)
class BillingPeriodInfo:
    billing_period: str
    period_start: datetime
    period_end: datetime


@dataclass(frozen=True)
class UsageWarningInfo:
    remaining_messages: int
    usage_percentage: float
    is_limit_reached: bool
    warning_level: WarningLevel
    warning_threshold: Optional[int]
    warning_message: Optional[str]


@dataclass
class QuotaReservationResult:
    allowed: bool
    is_duplicate: bool
    usage: TenantMonthlyUsage
    user_message: Optional[WidgetMessage] = None


def get_current_billing_period(now: Optional[datetime] = None) -> BillingPeriodInfo:
    """Compute the current UTC calendar month period bounds and next reset timestamp."""
    if now is None:
        utc_now = datetime.now(timezone.utc)
    elif now.tzinfo is None:
        utc_now = now.replace(tzinfo=timezone.utc)
    else:
        utc_now = now.astimezone(timezone.utc)

    billing_period = f"{utc_now.year:04d}-{utc_now.month:02d}"
    period_start = datetime(utc_now.year, utc_now.month, 1, 0, 0, 0, tzinfo=timezone.utc)
    if utc_now.month == 12:
        period_end = datetime(utc_now.year + 1, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    else:
        period_end = datetime(utc_now.year, utc_now.month + 1, 1, 0, 0, 0, tzinfo=timezone.utc)

    return BillingPeriodInfo(
        billing_period=billing_period,
        period_start=period_start,
        period_end=period_end,
    )


def resolve_tenant_monthly_limit(db: Session, tenant_id: uuid.UUID) -> Tuple[str, int]:
    """
    Resolve effective (plan_tier, monthly_limit) for a tenant.
    Checks tenant-level override first, then configured plan tiers, then DEFAULT_MONTHLY_MESSAGE_LIMIT.
    """
    settings = get_settings()
    row = (
        db.query(Tenant.plan_tier, Tenant.monthly_message_limit)
        .filter(Tenant.id == tenant_id)
        .first()
    )
    if row is None:
        return "starter", settings.DEFAULT_MONTHLY_MESSAGE_LIMIT

    plan_tier = (row[0] or "starter").strip().lower()
    custom_limit = row[1]

    if custom_limit is not None:
        return plan_tier, max(0, int(custom_limit))

    plan_limit = settings.PLAN_MONTHLY_LIMITS.get(plan_tier)
    if plan_limit is not None:
        return plan_tier, max(0, int(plan_limit))

    return plan_tier, settings.DEFAULT_MONTHLY_MESSAGE_LIMIT


def compute_usage_warnings(messages_used: int, monthly_limit: int) -> UsageWarningInfo:
    """Calculate remaining quota, percentage, and threshold warnings (80%, 90%, 100%)."""
    settings = get_settings()
    remaining = max(0, monthly_limit - messages_used)

    if monthly_limit <= 0:
        usage_pct = 100.0 if messages_used > 0 else 100.0
    else:
        usage_pct = round((messages_used / monthly_limit) * 100.0, 1)

    is_limit_reached = messages_used >= monthly_limit

    if is_limit_reached:
        return UsageWarningInfo(
            remaining_messages=0,
            usage_percentage=min(100.0, usage_pct) if monthly_limit > 0 else 100.0,
            is_limit_reached=True,
            warning_level="exceeded",
            warning_threshold=settings.USAGE_WARNING_THRESHOLD_100,
            warning_message=(
                f"You have reached your monthly message limit of {monthly_limit:,} messages. "
                "Your chatbot will resume when your allowance resets."
            ),
        )

    def _format_pct(pct: float) -> str:
        return f"{int(pct)}" if pct.is_integer() else f"{pct:.1f}"

    if messages_used * 100 >= monthly_limit * settings.USAGE_WARNING_THRESHOLD_90:
        return UsageWarningInfo(
            remaining_messages=remaining,
            usage_percentage=usage_pct,
            is_limit_reached=False,
            warning_level="critical",
            warning_threshold=settings.USAGE_WARNING_THRESHOLD_90,
            warning_message=(
                f"Your workspace has used {_format_pct(usage_pct)}% of its monthly message allowance "
                f"({messages_used:,} / {monthly_limit:,})."
            ),
        )

    if messages_used * 100 >= monthly_limit * settings.USAGE_WARNING_THRESHOLD_80:
        return UsageWarningInfo(
            remaining_messages=remaining,
            usage_percentage=usage_pct,
            is_limit_reached=False,
            warning_level="warning",
            warning_threshold=settings.USAGE_WARNING_THRESHOLD_80,
            warning_message=(
                f"Your workspace has used {_format_pct(usage_pct)}% of its monthly message allowance "
                f"({messages_used:,} / {monthly_limit:,})."
            ),
        )

    return UsageWarningInfo(
        remaining_messages=remaining,
        usage_percentage=usage_pct,
        is_limit_reached=False,
        warning_level="none",
        warning_threshold=None,
        warning_message=None,
    )


def ensure_usage_record(
    db: Session,
    tenant_id: uuid.UUID,
    now: Optional[datetime] = None,
) -> TenantMonthlyUsage:
    """
    Atomically get or create the TenantMonthlyUsage row for the tenant's current UTC month.
    Uses dialect-safe ON CONFLICT DO NOTHING to prevent duplicate records under concurrency.
    """
    period = get_current_billing_period(now)
    existing = (
        db.query(TenantMonthlyUsage)
        .filter(
            TenantMonthlyUsage.tenant_id == tenant_id,
            TenantMonthlyUsage.billing_period == period.billing_period,
        )
        .first()
    )
    if existing is not None:
        return existing

    _, monthly_limit = resolve_tenant_monthly_limit(db, tenant_id)
    utc_now = datetime.now(timezone.utc)
    values = {
        "id": uuid.uuid4(),
        "tenant_id": tenant_id,
        "billing_period": period.billing_period,
        "period_start": period.period_start,
        "period_end": period.period_end,
        "messages_used": 0,
        "monthly_limit": monthly_limit,
        "created_at": utc_now,
        "updated_at": utc_now,
    }

    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "postgresql":
        stmt = (
            pg_insert(TenantMonthlyUsage)
            .values(**values)
            .on_conflict_do_nothing(index_elements=["tenant_id", "billing_period"])
        )
        db.execute(stmt)
        db.flush()
    elif dialect_name == "sqlite":
        stmt = (
            sqlite_insert(TenantMonthlyUsage)
            .values(**values)
            .on_conflict_do_nothing(index_elements=["tenant_id", "billing_period"])
        )
        db.execute(stmt)
        db.flush()
    else:
        try:
            with db.begin_nested():
                db.add(TenantMonthlyUsage(**values))
                db.flush()
        except IntegrityError:
            pass

    record = (
        db.query(TenantMonthlyUsage)
        .filter(
            TenantMonthlyUsage.tenant_id == tenant_id,
            TenantMonthlyUsage.billing_period == period.billing_period,
        )
        .first()
    )
    if record is None:
        raise RuntimeError(f"Failed to initialize monthly usage record for tenant {tenant_id}")
    return record


def get_existing_message_by_request_id(
    db: Session,
    tenant_id: uuid.UUID,
    request_id: Optional[str],
) -> Optional[WidgetMessage]:
    """Lookup an already-recorded visitor message by `(tenant_id, request_id)` for idempotency."""
    if not request_id or not request_id.strip():
        return None
    clean_id = request_id.strip()[:128]
    return (
        db.query(WidgetMessage)
        .filter(
            WidgetMessage.tenant_id == tenant_id,
            WidgetMessage.request_id == clean_id,
        )
        .first()
    )


def get_assistant_reply_for_user_message(
    db: Session,
    user_message: WidgetMessage,
) -> Optional[WidgetMessage]:
    """Find the assistant message generated in response to a specific user message."""
    return (
        db.query(WidgetMessage)
        .filter(
            WidgetMessage.session_id == user_message.session_id,
            WidgetMessage.tenant_id == user_message.tenant_id,
            WidgetMessage.role == "assistant",
            WidgetMessage.created_at >= user_message.created_at,
        )
        .order_by(WidgetMessage.created_at.asc())
        .first()
    )


def is_tenant_quota_exceeded(
    db: Session,
    tenant_id: uuid.UUID,
    now: Optional[datetime] = None,
) -> bool:
    """Lightweight read check to see if a tenant has exhausted its current UTC monthly limit."""
    period = get_current_billing_period(now)
    record = (
        db.query(TenantMonthlyUsage)
        .filter(
            TenantMonthlyUsage.tenant_id == tenant_id,
            TenantMonthlyUsage.billing_period == period.billing_period,
        )
        .first()
    )
    if record is None:
        _, limit = resolve_tenant_monthly_limit(db, tenant_id)
        return limit <= 0
    return record.messages_used >= record.monthly_limit


def _reserve_quota_tx(
    db: Session,
    tenant_id: uuid.UUID,
    session_id: uuid.UUID,
    user_message_content: str,
    clean_request_id: Optional[str],
    now: Optional[datetime],
) -> QuotaReservationResult:
    period = get_current_billing_period(now)

    # 1. Ensure usage row exists for current UTC month and commit it so concurrent
    #    transactions observe a committed row for atomic conditional UPDATE.
    usage = ensure_usage_record(db, tenant_id, now=now)

    # 2. Check idempotency before attempting increment
    if clean_request_id is not None:
        existing_msg = get_existing_message_by_request_id(db, tenant_id, clean_request_id)
        if existing_msg is not None:
            return QuotaReservationResult(
                allowed=True,
                is_duplicate=True,
                usage=usage,
                user_message=existing_msg,
            )

    # 3. Atomic conditional UPDATE: only increments when messages_used < monthly_limit.
    #    In PostgreSQL READ COMMITTED, concurrent writers block on the row lock and re-evaluate
    #    the WHERE clause against the latest committed value, preventing over-counting.
    utc_now = datetime.now(timezone.utc)
    upd = (
        update(TenantMonthlyUsage)
        .where(
            TenantMonthlyUsage.tenant_id == tenant_id,
            TenantMonthlyUsage.billing_period == period.billing_period,
            TenantMonthlyUsage.messages_used < TenantMonthlyUsage.monthly_limit,
        )
        .values(
            messages_used=TenantMonthlyUsage.messages_used + 1,
            updated_at=utc_now,
        )
    )
    res = db.execute(upd)

    if res.rowcount == 0:
        # Quota reached; ensure initial 0-row (if newly created) is persisted cleanly
        db.commit()
        db.expire_all()
        latest_usage = (
            db.query(TenantMonthlyUsage)
            .filter(
                TenantMonthlyUsage.tenant_id == tenant_id,
                TenantMonthlyUsage.billing_period == period.billing_period,
            )
            .first()
        )
        return QuotaReservationResult(
            allowed=False,
            is_duplicate=False,
            usage=latest_usage or usage,
            user_message=None,
        )

    # 4. Record the visitor message in the SAME atomic transaction as the quota increment
    user_msg = WidgetMessage(
        id=uuid.uuid4(),
        session_id=session_id,
        tenant_id=tenant_id,
        role="user",
        content=user_message_content,
        request_id=clean_request_id,
    )
    db.add(user_msg)

    try:
        db.commit()
    except IntegrityError:
        # Concurrent duplicate request_id raced past step 2: rollback rolls back BOTH
        # the messages_used increment and the duplicate message insert.
        db.rollback()
        if clean_request_id is not None:
            existing_msg = get_existing_message_by_request_id(db, tenant_id, clean_request_id)
            if existing_msg is not None:
                latest_usage = ensure_usage_record(db, tenant_id, now=now)
                return QuotaReservationResult(
                    allowed=True,
                    is_duplicate=True,
                    usage=latest_usage,
                    user_message=existing_msg,
                )
        raise

    db.refresh(user_msg)
    db.expire_all()
    latest_usage = (
        db.query(TenantMonthlyUsage)
        .filter(
            TenantMonthlyUsage.tenant_id == tenant_id,
            TenantMonthlyUsage.billing_period == period.billing_period,
        )
        .first()
    )
    return QuotaReservationResult(
        allowed=True,
        is_duplicate=False,
        usage=latest_usage or usage,
        user_message=user_msg,
    )


def reserve_message_quota_and_record_user_message(
    db: Session,
    tenant_id: uuid.UUID,
    session_id: uuid.UUID,
    user_message_content: str,
    request_id: Optional[str] = None,
    now: Optional[datetime] = None,
) -> QuotaReservationResult:
    """
    Atomically reserve 1 message from the tenant's monthly allowance and record the visitor message.
    Commits immediately so database locks are never held during RAG/LLM calls.
    """
    clean_request_id = request_id.strip()[:128] if request_id and request_id.strip() else None
    dialect_name = db.bind.dialect.name if db.bind is not None else ""

    if dialect_name == "sqlite":
        lock = _get_sqlite_tenant_lock(tenant_id)
        with lock:
            return _reserve_quota_tx(
                db=db,
                tenant_id=tenant_id,
                session_id=session_id,
                user_message_content=user_message_content,
                clean_request_id=clean_request_id,
                now=now,
            )

    return _reserve_quota_tx(
        db=db,
        tenant_id=tenant_id,
        session_id=session_id,
        user_message_content=user_message_content,
        clean_request_id=clean_request_id,
        now=now,
    )


def get_current_usage_summary(
    db: Session,
    tenant_id: uuid.UUID,
    now: Optional[datetime] = None,
) -> CurrentUsageResponse:
    """Return current UTC calendar month usage, limit, reset date, and warning status for a tenant."""
    period = get_current_billing_period(now)
    plan_tier, resolved_limit = resolve_tenant_monthly_limit(db, tenant_id)

    record = (
        db.query(TenantMonthlyUsage)
        .filter(
            TenantMonthlyUsage.tenant_id == tenant_id,
            TenantMonthlyUsage.billing_period == period.billing_period,
        )
        .first()
    )

    messages_used = record.messages_used if record is not None else 0
    monthly_limit = record.monthly_limit if record is not None else resolved_limit
    updated_at = record.updated_at if record is not None else None

    warnings = compute_usage_warnings(messages_used=messages_used, monthly_limit=monthly_limit)

    return CurrentUsageResponse(
        tenant_id=tenant_id,
        plan_tier=plan_tier,
        billing_period=period.billing_period,
        period_start=period.period_start,
        period_end=period.period_end,
        next_reset_date=period.period_end,
        messages_used=messages_used,
        monthly_limit=monthly_limit,
        remaining_messages=warnings.remaining_messages,
        usage_percentage=warnings.usage_percentage,
        is_limit_reached=warnings.is_limit_reached,
        warning_level=warnings.warning_level,
        warning_threshold=warnings.warning_threshold,
        warning_message=warnings.warning_message,
        updated_at=updated_at,
    )


def get_usage_history(
    db: Session,
    tenant_id: uuid.UUID,
    limit: int = 12,
    offset: int = 0,
    now: Optional[datetime] = None,
) -> UsageHistoryResponse:
    """Return preserved historical monthly usage records for the tenant, newest period first."""
    period = get_current_billing_period(now)
    plan_tier, current_limit = resolve_tenant_monthly_limit(db, tenant_id)

    base_query = db.query(TenantMonthlyUsage).filter(
        TenantMonthlyUsage.tenant_id == tenant_id
    )
    total = base_query.count()
    rows: List[TenantMonthlyUsage] = (
        base_query.order_by(desc(TenantMonthlyUsage.billing_period))
        .offset(offset)
        .limit(limit)
        .all()
    )

    items: List[MonthlyUsageHistoryItem] = []
    for row in rows:
        warnings = compute_usage_warnings(row.messages_used, row.monthly_limit)
        items.append(
            MonthlyUsageHistoryItem(
                id=row.id,
                billing_period=row.billing_period,
                period_start=row.period_start,
                period_end=row.period_end,
                messages_used=row.messages_used,
                monthly_limit=row.monthly_limit,
                remaining_messages=warnings.remaining_messages,
                usage_percentage=warnings.usage_percentage,
                is_limit_reached=warnings.is_limit_reached,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
        )

    return UsageHistoryResponse(
        items=items,
        total=total,
        plan_tier=plan_tier,
        current_monthly_limit=current_limit,
        next_reset_date=period.period_end,
    )


def get_usage_limits(
    db: Session,
    tenant_id: uuid.UUID,
    now: Optional[datetime] = None,
) -> UsageLimitsResponse:
    """Return the tenant's plan tier, current monthly message limit, and next UTC reset date."""
    settings = get_settings()
    period = get_current_billing_period(now)
    plan_tier, monthly_limit = resolve_tenant_monthly_limit(db, tenant_id)

    return UsageLimitsResponse(
        tenant_id=tenant_id,
        plan_tier=plan_tier,
        monthly_limit=monthly_limit,
        billing_period=period.billing_period,
        period_start=period.period_start,
        next_reset_date=period.period_end,
        available_plans=dict(settings.PLAN_MONTHLY_LIMITS),
    )

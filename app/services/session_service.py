"""
app/services/session_service.py – Server-side refresh-token session lifecycle & cookies.

Implements:
- Cryptographically random opaque refresh tokens (SHA-256 hashed at rest).
- Concurrency-safe refresh-token rotation using row-level locks / serialized
  locking plus atomic conditional updates.
- Refresh-token reuse detection revoking the entire token family.
- Active session-family verification so server-side logout takes immediate effect.
- Secure HttpOnly cookie serialization and deletion helpers.
"""

from __future__ import annotations

import hashlib
import ipaddress
import logging
import secrets
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Request, Response
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.user import User
from app.models.user_session import UserSession

logger = logging.getLogger(__name__)

# Process-local lock used only when running on SQLite (which ignores SELECT FOR UPDATE)
# so concurrent refresh tests serialize identically to Postgres row locks.
_sqlite_rotation_lock = threading.RLock()


class RefreshTokenError(Exception):
    """Base error for invalid, expired, revoked, or reused refresh tokens."""


class RefreshTokenReuseError(RefreshTokenError):
    """Raised when an already-rotated or revoked refresh token is presented."""


class RefreshTokenExpiredError(RefreshTokenError):
    """Raised when the refresh token has expired."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g. from SQLite) to UTC-aware datetimes."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def generate_refresh_token() -> str:
    """Generate a high-entropy cryptographically secure opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Compute the SHA-256 hex digest of an opaque refresh token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def mask_ip_address(raw_ip: Optional[str]) -> Optional[str]:
    """Anonymize IP address (zero last IPv4 octet or truncate IPv6 to /48)."""
    if not raw_ip:
        return None
    candidate = raw_ip.split(",")[0].strip()
    try:
        ip_obj = ipaddress.ip_address(candidate)
    except ValueError:
        return None
    if isinstance(ip_obj, ipaddress.IPv4Address):
        parts = str(ip_obj).split(".")
        return f"{parts[0]}.{parts[1]}.{parts[2]}.0"
    network = ipaddress.ip_network(f"{ip_obj}/48", strict=False)
    return str(network)


def _extract_client_metadata(request: Optional[Request]) -> tuple[Optional[str], Optional[str]]:
    if request is None:
        return None, None
    ua = request.headers.get("user-agent")
    if ua:
        ua = ua[:512]
    forwarded_for = request.headers.get("x-forwarded-for")
    client_host = request.client.host if request.client else None
    masked_ip = mask_ip_address(forwarded_for or client_host)
    return ua, masked_ip


def create_session(
    db: Session,
    user_id: uuid.UUID,
    request: Optional[Request] = None,
    *,
    token_family_id: Optional[uuid.UUID] = None,
) -> tuple[UserSession, str]:
    """
    Create a new persisted UserSession and return ``(session, raw_refresh_token)``.
    Caller is responsible for committing the transaction (unless rotating).
    """
    settings = get_settings()
    now = _utc_now()
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    raw_token = generate_refresh_token()
    token_hash = hash_refresh_token(raw_token)
    ua, masked_ip = _extract_client_metadata(request)

    session = UserSession(
        id=uuid.uuid4(),
        user_id=user_id,
        refresh_token_hash=token_hash,
        token_family_id=token_family_id or uuid.uuid4(),
        created_at=now,
        expires_at=expires_at,
        last_used_at=now,
        user_agent=ua,
        ip_address=masked_ip,
    )
    db.add(session)
    db.flush()
    return session, raw_token


def revoke_session_family(
    db: Session,
    family_id: uuid.UUID,
    reason: str = "logout",
) -> int:
    """Revoke every active session row belonging to ``token_family_id``."""
    now = _utc_now()
    stmt = (
        update(UserSession)
        .where(
            UserSession.token_family_id == family_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now, revoked_reason=reason)
    )
    result = db.execute(stmt)
    return int(result.rowcount or 0)


def revoke_all_user_sessions(
    db: Session,
    user_id: uuid.UUID,
    reason: str = "logout_all",
) -> int:
    """Revoke every active session belonging to ``user_id``."""
    now = _utc_now()
    stmt = (
        update(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now, revoked_reason=reason)
    )
    result = db.execute(stmt)
    return int(result.rowcount or 0)


def is_session_family_active(
    db: Session,
    user_id: uuid.UUID,
    family_id: uuid.UUID,
) -> bool:
    """
    Verify that ``family_id`` for ``user_id`` has at least one non-revoked,
    non-expired session row. Enables immediate server-side logout & reuse revocation.
    """
    now = _utc_now()
    active_row = (
        db.query(UserSession.id)
        .filter(
            UserSession.user_id == user_id,
            UserSession.token_family_id == family_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
        .first()
    )
    return active_row is not None


def _is_sqlite_backend(db: Session) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "sqlite"


def rotate_refresh_session(
    db: Session,
    raw_refresh_token: str,
    request: Optional[Request] = None,
) -> tuple[User, UserSession, str]:
    """
    Validate and atomically rotate a refresh token.

    Concurrency & Reuse Guarantees:
    - Uses ``SELECT ... FOR UPDATE`` on PostgreSQL (or ``_sqlite_rotation_lock``
      on SQLite) plus an atomic conditional ``UPDATE ... WHERE revoked_at IS NULL``.
    - If a previously rotated or revoked token is presented again, revokes the
      entire ``token_family_id`` and raises ``RefreshTokenReuseError``.
    """
    if not raw_refresh_token:
        raise RefreshTokenError("Missing refresh token")

    token_hash = hash_refresh_token(raw_refresh_token)
    is_sqlite = _is_sqlite_backend(db)

    def _execute_rotation() -> tuple[User, UserSession, str]:
        now = _utc_now()
        if is_sqlite:
            db.expire_all()
            session = (
                db.query(UserSession)
                .filter(UserSession.refresh_token_hash == token_hash)
                .populate_existing()
                .first()
            )
        else:
            session = (
                db.query(UserSession)
                .filter(UserSession.refresh_token_hash == token_hash)
                .with_for_update()
                .first()
            )

        if session is None:
            raise RefreshTokenError("Invalid refresh token")

        if session.revoked_at is not None:
            revoke_session_family(
                db,
                session.token_family_id,
                reason="refresh_token_reuse_detected",
            )
            db.commit()
            logger.warning(
                "Refresh token reuse detected for user_id=%s family=%s",
                session.user_id,
                session.token_family_id,
            )
            raise RefreshTokenReuseError("Refresh token reuse detected")

        if _as_utc(session.expires_at) <= now:
            stmt = (
                update(UserSession)
                .where(
                    UserSession.id == session.id,
                    UserSession.revoked_at.is_(None),
                )
                .values(revoked_at=now, revoked_reason="expired")
            )
            db.execute(stmt)
            db.commit()
            raise RefreshTokenExpiredError("Refresh token has expired")

        user = db.query(User).filter(User.id == session.user_id).first()
        if user is None:
            revoke_session_family(db, session.token_family_id, reason="user_missing")
            db.commit()
            raise RefreshTokenError("Session owner does not exist")

        new_session, new_raw_token = create_session(
            db,
            user_id=session.user_id,
            request=request,
            token_family_id=session.token_family_id,
        )

        # Atomic conditional update ensures only one worker can ever consume this row.
        rotate_stmt = (
            update(UserSession)
            .where(
                UserSession.id == session.id,
                UserSession.revoked_at.is_(None),
            )
            .values(
                revoked_at=now,
                revoked_reason="rotated",
                last_used_at=now,
                replaced_by_session_id=new_session.id,
            )
        )
        res = db.execute(rotate_stmt)
        if (res.rowcount or 0) != 1:
            db.rollback()
            revoke_session_family(
                db,
                session.token_family_id,
                reason="refresh_token_reuse_detected",
            )
            db.commit()
            raise RefreshTokenReuseError("Concurrent refresh token reuse detected")

        db.commit()
        db.refresh(new_session)
        return user, new_session, new_raw_token

    if is_sqlite:
        with _sqlite_rotation_lock:
            return _execute_rotation()
    return _execute_rotation()


def revoke_session_by_refresh_token(
    db: Session,
    raw_refresh_token: Optional[str],
    reason: str = "logout",
) -> Optional[uuid.UUID]:
    """Identify the session family from a refresh token and revoke it."""
    if not raw_refresh_token:
        return None
    token_hash = hash_refresh_token(raw_refresh_token)
    session = (
        db.query(UserSession)
        .filter(UserSession.refresh_token_hash == token_hash)
        .first()
    )
    if session is None:
        return None
    revoke_session_family(db, session.token_family_id, reason=reason)
    return session.token_family_id


def cleanup_expired_sessions(
    db: Session,
    retention_days: Optional[int] = None,
) -> int:
    """
    Remove expired or long-revoked session records older than ``retention_days``
    so audit/reuse detection remains intact during the active window.
    """
    settings = get_settings()
    days = retention_days if retention_days is not None else settings.SESSION_RETENTION_DAYS
    cutoff = _utc_now() - timedelta(days=days)
    deleted = (
        db.query(UserSession)
        .filter(
            (UserSession.expires_at < cutoff)
            | ((UserSession.revoked_at.isnot(None)) & (UserSession.revoked_at < cutoff))
        )
        .delete(synchronize_session=False)
    )
    db.commit()
    return int(deleted or 0)


def set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    csrf_token: Optional[str] = None,
) -> None:
    """Attach HttpOnly access/refresh cookies and (optional) CSRF cookie."""
    settings = get_settings()
    common = {
        "domain": settings.AUTH_COOKIE_DOMAIN or None,
        "secure": settings.cookie_secure,
        "samesite": settings.AUTH_COOKIE_SAMESITE,
    }
    response.set_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path=settings.ACCESS_COOKIE_PATH,
        **common,
    )
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path=settings.REFRESH_COOKIE_PATH,
        **common,
    )
    if csrf_token:
        set_csrf_cookie(response, csrf_token)


def set_csrf_cookie(response: Response, csrf_token: str) -> None:
    """Set the non-HttpOnly double-submit CSRF cookie and response header."""
    settings = get_settings()
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path="/",
        domain=settings.AUTH_COOKIE_DOMAIN or None,
        secure=settings.cookie_secure,
        samesite=settings.AUTH_COOKIE_SAMESITE,
    )
    response.headers[settings.CSRF_HEADER_NAME] = csrf_token


def clear_auth_cookies(response: Response) -> None:
    """Clear access, refresh, and CSRF cookies using identical attributes."""
    settings = get_settings()
    domain = settings.AUTH_COOKIE_DOMAIN or None
    secure = settings.cookie_secure
    samesite = settings.AUTH_COOKIE_SAMESITE

    response.delete_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        path=settings.ACCESS_COOKIE_PATH,
        domain=domain,
        secure=secure,
        samesite=samesite,
    )
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        domain=domain,
        secure=secure,
        samesite=samesite,
    )
    response.delete_cookie(
        key=settings.CSRF_COOKIE_NAME,
        path="/",
        domain=domain,
        secure=secure,
        samesite=samesite,
    )

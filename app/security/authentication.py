"""app/security/authentication.py – JWT-based authentication with Argon2id password hashing."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.user import User

logger = logging.getLogger(__name__)

# Argon2id password context
pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(
    subject: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a signed JWT access token for a given subject (user id)."""
    settings = get_settings()
    if expires_delta is None:
        expires_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    now = datetime.now(timezone.utc)
    expire = now + expires_delta

    to_encode = {
        "sub": str(subject),
        "iat": now,
        "exp": expire,
        "jti": str(uuid.uuid4()),  # unique token ID for potential revocation
    }
    encoded_jwt = jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    return encoded_jwt


def decode_access_token(token: str) -> Optional[str]:
    """
    Decode and verify a JWT token.
    Returns the subject (user id) string or None if invalid.
    Never raises; returns None on any error.
    """
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        sub: Optional[str] = payload.get("sub")
        return sub
    except JWTError as exc:
        logger.debug("JWT decode error: %s", exc)
        return None


def get_user_by_email(db: Session, email: str) -> Optional[User]:
    """Fetch a user by email address."""
    return db.query(User).filter(User.email == email).first()


def get_user_by_id(db: Session, user_id: uuid.UUID) -> Optional[User]:
    """Fetch a user by primary key UUID."""
    return db.query(User).filter(User.id == user_id).first()


def authenticate_user(db: Session, email: str, password: str) -> Optional[User]:
    """
    Authenticate a user by email and password.
    Returns the User on success, None on failure.
    """
    user = get_user_by_email(db, email)
    if user is None:
        # Run hash verification anyway to prevent timing attacks
        pwd_context.dummy_verify()
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def register_user(db: Session, email: str, password: str) -> User:
    """
    Create a new user with a hashed password.
    Raises ValueError if email is already registered.
    """
    existing = get_user_by_email(db, email)
    if existing is not None:
        raise ValueError(f"Email '{email}' is already registered.")

    user = User(
        email=email.lower().strip(),
        password_hash=hash_password(password),
    )
    db.add(user)
    db.flush()  # flush to get the generated id without committing
    logger.info("Registered new user id=%s", user.id)
    return user

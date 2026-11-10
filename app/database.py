"""
app/database.py – SQLAlchemy 2.x async engine and session factory.
Uses psycopg3 (psycopg) driver with Neon PostgreSQL.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger(__name__)


def _build_engine():
    settings = get_settings()
    engine = create_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True,        # check connections before use
        pool_size=5,
        max_overflow=10,
        pool_timeout=30,
        pool_recycle=1800,         # recycle connections every 30 min
        echo=(settings.APP_ENV == "development"),
    )
    return engine


# Module-level engine – created lazily on first access
_engine = None
_SessionLocal = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = _build_engine()
    return _engine


def get_session_factory():
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _SessionLocal


# ------------------------------------------------------------------ #
# Declarative base
# ------------------------------------------------------------------ #

class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""
    pass


# ------------------------------------------------------------------ #
# Session dependency
# ------------------------------------------------------------------ #

@contextmanager
def get_db_context() -> Generator[Session, None, None]:
    """Context manager that yields a database session and rolls back on error."""
    SessionLocal = get_session_factory()
    session: Session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session."""
    SessionLocal = get_session_factory()
    session: Session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


from sqlalchemy.engine.url import make_url


def get_sanitized_db_url(url: str | None = None) -> str:
    """Return the database URL with password masked."""
    if url is None:
        url = get_settings().DATABASE_URL
    try:
        return make_url(url).render_as_string(hide_password=True)
    except Exception:
        return "<sanitized_database_url>"


def check_db_connection() -> bool:
    """Verify the database connection is alive. Returns True on success."""
    try:
        with get_db_context() as db:
            db.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        sanitized_url = get_sanitized_db_url()
        err_msg = str(exc)
        try:
            settings = get_settings()
            parsed = make_url(settings.DATABASE_URL)
            if parsed.password and parsed.password in err_msg:
                err_msg = err_msg.replace(parsed.password, "******")
        except Exception:
            pass
        logger.error("Database connectivity check failed for %s: %s", sanitized_url, err_msg)
        return False

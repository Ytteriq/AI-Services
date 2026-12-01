"""
tests/conftest.py – Shared test fixtures.

Uses an in-memory SQLite database for unit tests.
Integration tests require a real DATABASE_URL environment variable.
"""

from __future__ import annotations

import io
import os
import uuid
import tempfile
from pathlib import Path
from typing import Generator
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

# Set test environment BEFORE importing app
os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://placeholder/placeholder")
os.environ.setdefault("SECRET_KEY", "test-secret-key-at-least-32-characters-long")

from app.database import Base, get_db
from app.main import app
from app.models.user import User
from app.models.user_session import UserSession
from app.models.tenant import Tenant
from app.models.tenant_membership import TenantMembership
from app.models.knowledge_base import KnowledgeBase
from app.models.data_source import DataSource, SourceType, SourceStatus
from app.models.ingestion_job import IngestionJob, JobStatus
from app.models.widget_config import WidgetConfig, WidgetSession, WidgetMessage
from app.security.authentication import create_access_token, hash_password


# ------------------------------------------------------------------ #
# In-memory SQLite engine for unit tests
# ------------------------------------------------------------------ #

TEST_DB_URL = "sqlite://"  # in-memory


@pytest.fixture(scope="session")
def engine():
    """Session-scoped SQLite engine."""
    _engine = create_engine(
        TEST_DB_URL,
        connect_args={"check_same_thread": False},
        echo=False,
    )
    # Enable foreign key enforcement in SQLite
    @event.listens_for(_engine, "connect")
    def set_sqlite_pragma(dbapi_conn, connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    # Create all tables
    # We need to handle SQLite not supporting some PG-specific types
    Base.metadata.create_all(bind=_engine)
    yield _engine
    Base.metadata.drop_all(bind=_engine)
    _engine.dispose()


@pytest.fixture(scope="function")
def db(engine) -> Generator[Session, None, None]:
    """Function-scoped database session that rolls back after each test."""
    connection = engine.connect()
    transaction = connection.begin()
    SessionLocal = sessionmaker(bind=connection, autoflush=False, autocommit=False)
    session = SessionLocal()

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture(scope="function")
def temp_storage(tmp_path: Path):
    """Temporary storage root for filesystem tests."""
    storage_dir = tmp_path / "tenants"
    storage_dir.mkdir(parents=True)
    with patch("app.services.local_storage.get_settings") as mock_settings:
        mock_settings.return_value.STORAGE_ROOT = str(storage_dir)
        yield storage_dir


@pytest.fixture(scope="function")
def client(db: Session, temp_storage: Path) -> TestClient:
    """Test client with overridden DB and storage."""
    def _override_get_db():
        yield db

    app.dependency_overrides[get_db] = _override_get_db

    with patch("app.services.local_storage.get_settings") as mock_storage_settings, \
         patch("app.config.get_settings") as mock_config:
        from unittest.mock import MagicMock
        settings_mock = MagicMock()
        settings_mock.STORAGE_ROOT = str(temp_storage)
        settings_mock.max_upload_size_bytes = 20 * 1024 * 1024
        settings_mock.MAX_UPLOAD_SIZE_MB = 20
        settings_mock.R2_ENABLED = False
        settings_mock.ALLOWED_CORS_ORIGINS = ["http://localhost:3000"]
        settings_mock.APP_NAME = "Test App"
        settings_mock.APP_ENV = "development"
        settings_mock.SECRET_KEY = "test-secret-key-at-least-32-characters-long"
        settings_mock.ALGORITHM = "HS256"
        settings_mock.ACCESS_TOKEN_EXPIRE_MINUTES = 15
        settings_mock.REFRESH_TOKEN_EXPIRE_DAYS = 7
        settings_mock.ACCESS_COOKIE_NAME = "nexusrag_access_token"
        settings_mock.REFRESH_COOKIE_NAME = "nexusrag_refresh_token"
        settings_mock.CSRF_COOKIE_NAME = "nexusrag_csrf_token"
        settings_mock.CSRF_HEADER_NAME = "X-CSRF-Token"
        settings_mock.CSRF_PROTECTION_ENABLED = True
        settings_mock.AUTH_COOKIE_DOMAIN = None
        settings_mock.AUTH_COOKIE_SAMESITE = "lax"
        settings_mock.AUTH_COOKIE_SECURE = False
        settings_mock.ACCESS_COOKIE_PATH = "/"
        settings_mock.REFRESH_COOKIE_PATH = "/api/v1/auth"
        settings_mock.SESSION_RETENTION_DAYS = 30
        settings_mock.cookie_secure = False
        mock_storage_settings.return_value = settings_mock
        mock_config.return_value = settings_mock

        with TestClient(app) as c:
            yield c

    app.dependency_overrides.clear()


# ------------------------------------------------------------------ #
# Common fixture helpers
# ------------------------------------------------------------------ #

@pytest.fixture
def user_a(db: Session) -> User:
    user = User(
        id=uuid.uuid4(),
        email="user_a@example.com",
        password_hash=hash_password("password123"),
    )
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def user_b(db: Session) -> User:
    user = User(
        id=uuid.uuid4(),
        email="user_b@example.com",
        password_hash=hash_password("password456"),
    )
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def tenant_a(db: Session, user_a: User) -> Tenant:
    tenant = Tenant(id=uuid.uuid4(), name="Tenant Alpha", status="active", owner_id=user_a.id)
    db.add(tenant)
    db.flush()
    return tenant


@pytest.fixture
def tenant_b(db: Session, user_b: User) -> Tenant:
    tenant = Tenant(id=uuid.uuid4(), name="Tenant Beta", status="active", owner_id=user_b.id)
    db.add(tenant)
    db.flush()
    return tenant


@pytest.fixture
def membership_a(db: Session, user_a: User, tenant_a: Tenant) -> TenantMembership:
    m = TenantMembership(tenant_id=tenant_a.id, user_id=user_a.id)
    db.add(m)
    db.flush()
    return m


@pytest.fixture
def membership_b(db: Session, user_b: User, tenant_b: Tenant) -> TenantMembership:
    m = TenantMembership(tenant_id=tenant_b.id, user_id=user_b.id)
    db.add(m)
    db.flush()
    return m


@pytest.fixture
def kb_a(db: Session, tenant_a: Tenant) -> KnowledgeBase:
    kb = KnowledgeBase(id=uuid.uuid4(), tenant_id=tenant_a.id, name="KB Alpha", status="active")
    db.add(kb)
    db.flush()
    return kb


@pytest.fixture
def kb_b(db: Session, tenant_b: Tenant) -> KnowledgeBase:
    kb = KnowledgeBase(id=uuid.uuid4(), tenant_id=tenant_b.id, name="KB Beta", status="active")
    db.add(kb)
    db.flush()
    return kb


def make_token(user: User) -> str:
    return create_access_token(str(user.id))


def auth_headers(user: User) -> dict:
    """Create a persisted session + HttpOnly access cookie + CSRF header/cookie."""
    from sqlalchemy.orm import object_session
    from app.security.csrf import generate_csrf_token
    from app.services.session_service import create_session

    db_session = object_session(user)
    if db_session is None:
        raise RuntimeError("auth_headers(user) requires a session-bound User instance")

    session_row, _ = create_session(db_session, user.id)
    db_session.flush()
    access_token = create_access_token(
        str(user.id),
        session_id=str(session_row.id),
        token_family_id=str(session_row.token_family_id),
    )
    csrf_token = generate_csrf_token()
    return {
        "Cookie": (
            f"nexusrag_access_token={access_token}; "
            f"nexusrag_csrf_token={csrf_token}"
        ),
        "X-CSRF-Token": csrf_token,
    }

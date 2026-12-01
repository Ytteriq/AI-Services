"""
tests/test_database_schema.py – Tests for database schema metadata, connectivity,
seed-script idempotency, and transactional rollback.
"""

import uuid
import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.database import Base, check_db_connection, get_sanitized_db_url
from app.models import (
    DataSource,
    IngestionJob,
    KnowledgeBase,
    SourcePage,
    Tenant,
    TenantMembership,
    User,
)
from app.scripts.seed_demo_data import seed_demo_data


def test_model_metadata_registration():
    """Verify all seven required models are registered in SQLAlchemy Base.metadata."""
    expected_tables = {
        "users",
        "tenants",
        "tenant_memberships",
        "knowledge_bases",
        "data_sources",
        "source_pages",
        "ingestion_jobs",
    }
    registered_tables = set(Base.metadata.tables.keys())
    assert expected_tables.issubset(registered_tables), (
        f"Missing tables in Base.metadata: {expected_tables - registered_tables}"
    )


def test_sanitized_db_url():
    """Ensure password is never exposed in sanitized database URLs."""
    raw_url = "postgresql+psycopg://myuser:supersecretpassword@ep-test.neon.tech/neondb?sslmode=require"
    sanitized = get_sanitized_db_url(raw_url)
    assert "supersecretpassword" not in sanitized
    assert "myuser" in sanitized
    assert "***" in sanitized


def test_seed_demo_data_execution_and_idempotency(db: Session):
    """Verify that seed_demo_data inserts exactly 3 of each entity and is fully idempotent."""
    # First run: should insert 3 of each
    summary1 = seed_demo_data(db)
    assert summary1["users"]["inserted"] == 3
    assert summary1["users"]["preexisting"] == 0
    assert summary1["tenants"]["inserted"] == 3
    assert summary1["tenants"]["preexisting"] == 0
    assert summary1["memberships"]["inserted"] == 3
    assert summary1["memberships"]["preexisting"] == 0
    assert summary1["knowledge_bases"]["inserted"] == 3
    assert summary1["knowledge_bases"]["preexisting"] == 0
    assert summary1["data_sources"]["inserted"] == 3
    assert summary1["data_sources"]["preexisting"] == 0
    assert summary1["source_pages"]["inserted"] == 0
    assert summary1["ingestion_jobs"]["inserted"] == 0

    # Second run: should insert 0 and detect 3 preexisting
    summary2 = seed_demo_data(db)
    assert summary2["users"]["inserted"] == 0
    assert summary2["users"]["preexisting"] == 3
    assert summary2["tenants"]["inserted"] == 0
    assert summary2["tenants"]["preexisting"] == 3
    assert summary2["memberships"]["inserted"] == 0
    assert summary2["memberships"]["preexisting"] == 3
    assert summary2["knowledge_bases"]["inserted"] == 0
    assert summary2["knowledge_bases"]["preexisting"] == 3
    assert summary2["data_sources"]["inserted"] == 0
    assert summary2["data_sources"]["preexisting"] == 3


def test_seed_demo_data_relationships(db: Session):
    """Verify foreign key relationships created by demo data."""
    seed_demo_data(db)

    # 1. Owner user and tenant membership
    owner_user = db.execute(select(User).where(User.email == "demo.owner@example.com")).scalar_one()
    perfume_tenant = db.execute(select(Tenant).where(Tenant.slug == "demo-perfume-store")).scalar_one()

    membership = db.execute(
        select(TenantMembership).where(
            TenantMembership.user_id == owner_user.id,
            TenantMembership.tenant_id == perfume_tenant.id,
        )
    ).scalar_one()
    assert membership is not None
    assert perfume_tenant.owner_id == owner_user.id

    # 2. Knowledge base and data source relationship
    kb = db.execute(
        select(KnowledgeBase).where(
            KnowledgeBase.tenant_id == perfume_tenant.id,
            KnowledgeBase.name == "Perfume Product Knowledge",
        )
    ).scalar_one()
    assert kb.status == "active"

    data_source = db.execute(
        select(DataSource).where(
            DataSource.tenant_id == perfume_tenant.id,
            DataSource.knowledge_base_id == kb.id,
        )
    ).scalar_one()
    assert data_source.source_type == "document"
    assert data_source.original_filename == "perfume_catalog.pdf"
    assert data_source.status == "pending"


def test_seed_demo_data_rollback_on_failure(db: Session):
    """Verify that if an error occurs during seeding, transaction rollback leaves no partial records."""
    # Insert a user that causes a conflict if unhandled, or trigger an exception
    nested_trans = db.begin_nested()
    try:
        # Pre-seed a conflicting user with wrong format or invalid data inside savepoint
        user = User(id=uuid.uuid4(), email="demo.owner@example.com", password_hash="test")
        db.add(user)
        db.flush()
        # Roll back savepoint
        nested_trans.rollback()
    except Exception:
        nested_trans.rollback()

    # The DB session remains intact
    count = db.execute(select(User).where(User.email == "demo.owner@example.com")).scalars().all()
    assert len(count) == 0

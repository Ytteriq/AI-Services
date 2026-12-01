"""
app/scripts/seed_demo_data.py – Safe, repeatable demo data seeding script.

Inserts development sample records:
  - 3 Users
  - 3 Tenants
  - 3 Tenant Memberships
  - 3 Knowledge Bases
  - 3 Data Sources (1 per KB)
  - 0 Source Pages
  - 0 Ingestion Jobs

Idempotent: Safe to run multiple times without duplicating or corrupting data.
"""

from __future__ import annotations

import logging
import sys
import uuid
from typing import Any, Dict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_engine, get_sanitized_db_url, get_session_factory
from app.models.data_source import DataSource, SourceStatus, SourceType
from app.models.knowledge_base import KnowledgeBase
from app.models.tenant import Tenant
from app.models.tenant_membership import TenantMembership
from app.models.user import User
from app.security.authentication import hash_password

logger = logging.getLogger(__name__)

# Sample data specifications
DEMO_USERS = [
    {
        "email": "demo.owner@example.com",
        "description": "Demo tenant owner",
        "password": "DemoOwnerPassword123!",
    },
    {
        "email": "demo.admin@example.com",
        "description": "Demo tenant administrator",
        "password": "DemoAdminPassword123!",
    },
    {
        "email": "demo.member@example.com",
        "description": "Demo tenant member",
        "password": "DemoMemberPassword123!",
    },
]

DEMO_TENANTS = [
    {
        "name": "Demo Perfume Store",
        "slug": "demo-perfume-store",
        "status": "active",
    },
    {
        "name": "Demo Hotel",
        "slug": "demo-hotel",
        "status": "active",
    },
    {
        "name": "Demo Marketing Agency",
        "slug": "demo-marketing-agency",
        "status": "active",
    },
]

# (user_email, tenant_slug)
DEMO_MEMBERSHIPS = [
    ("demo.owner@example.com", "demo-perfume-store"),
    ("demo.admin@example.com", "demo-hotel"),
    ("demo.member@example.com", "demo-marketing-agency"),
]

# Explicit initial owner per seeded tenant
DEMO_TENANT_OWNERS = {
    "demo-perfume-store": "demo.owner@example.com",
    "demo-hotel": "demo.admin@example.com",
    "demo-marketing-agency": "demo.member@example.com",
}

# (tenant_slug, kb_name, status)
DEMO_KNOWLEDGE_BASES = [
    ("demo-perfume-store", "Perfume Product Knowledge", "active"),
    ("demo-hotel", "Hotel Information", "active"),
    ("demo-marketing-agency", "Marketing Services Knowledge", "active"),
]

# (tenant_slug, kb_name, source_type, filename, source_url, status)
DEMO_DATA_SOURCES = [
    (
        "demo-perfume-store",
        "Perfume Product Knowledge",
        SourceType.DOCUMENT.value,
        "perfume_catalog.pdf",
        None,
        SourceStatus.PENDING.value,
    ),
    (
        "demo-hotel",
        "Hotel Information",
        SourceType.WEBSITE.value,
        None,
        "https://example.com/hotel",
        SourceStatus.PENDING.value,
    ),
    (
        "demo-marketing-agency",
        "Marketing Services Knowledge",
        SourceType.DOCUMENT.value,
        "marketing_services.pdf",
        None,
        SourceStatus.PENDING.value,
    ),
]


def seed_demo_data(session: Session) -> Dict[str, Any]:
    """
    Seed demo data in dependency order within the provided session:
      1. Users
      2. Tenants
      3. Tenant Memberships
      4. Knowledge Bases
      5. Data Sources

    Returns a summary dict with inserted and preexisting counts.
    """
    summary: Dict[str, Dict[str, int]] = {
        "users": {"inserted": 0, "preexisting": 0},
        "tenants": {"inserted": 0, "preexisting": 0},
        "memberships": {"inserted": 0, "preexisting": 0},
        "knowledge_bases": {"inserted": 0, "preexisting": 0},
        "data_sources": {"inserted": 0, "preexisting": 0},
        "source_pages": {"inserted": 0, "preexisting": 0},
        "ingestion_jobs": {"inserted": 0, "preexisting": 0},
    }

    # ------------------------------------------------------------------ #
    # 1. Users
    # ------------------------------------------------------------------ #
    user_map: Dict[str, User] = {}
    for user_def in DEMO_USERS:
        email = user_def["email"].lower().strip()
        existing = session.execute(
            select(User).where(User.email == email)
        ).scalar_one_or_none()

        if existing is not None:
            user_map[email] = existing
            summary["users"]["preexisting"] += 1
            print(f"  [Users] Pre-existing: {email} (id={existing.id})")
        else:
            new_user = User(
                id=uuid.uuid4(),
                email=email,
                password_hash=hash_password(user_def["password"]),
            )
            session.add(new_user)
            session.flush()  # flush to assign ID
            user_map[email] = new_user
            summary["users"]["inserted"] += 1
            print(f"  [Users] Inserted: {email} (id={new_user.id})")

    # ------------------------------------------------------------------ #
    # 2. Tenants
    # ------------------------------------------------------------------ #
    tenant_map: Dict[str, Tenant] = {}
    for tenant_def in DEMO_TENANTS:
        slug = tenant_def["slug"]
        owner_email = DEMO_TENANT_OWNERS.get(slug)
        owner_user = user_map.get(owner_email) if owner_email else None
        existing = session.execute(
            select(Tenant).where(Tenant.slug == slug)
        ).scalar_one_or_none()

        if existing is not None:
            if existing.owner_id is None and owner_user is not None:
                existing.owner_id = owner_user.id
            tenant_map[slug] = existing
            summary["tenants"]["preexisting"] += 1
            print(f"  [Tenants] Pre-existing: {tenant_def['name']} ({slug})")
        else:
            new_tenant = Tenant(
                id=uuid.uuid4(),
                name=tenant_def["name"],
                slug=slug,
                status=tenant_def["status"],
                owner_id=owner_user.id if owner_user else None,
            )
            session.add(new_tenant)
            session.flush()
            tenant_map[slug] = new_tenant
            summary["tenants"]["inserted"] += 1
            print(f"  [Tenants] Inserted: {tenant_def['name']} ({slug}) (id={new_tenant.id})")

    # ------------------------------------------------------------------ #
    # 3. Tenant Memberships
    # ------------------------------------------------------------------ #
    for user_email, tenant_slug in DEMO_MEMBERSHIPS:
        user = user_map[user_email]
        tenant = tenant_map[tenant_slug]

        existing = session.execute(
            select(TenantMembership).where(
                TenantMembership.tenant_id == tenant.id,
                TenantMembership.user_id == user.id,
            )
        ).scalar_one_or_none()

        if existing is not None:
            summary["memberships"]["preexisting"] += 1
            print(f"  [Memberships] Pre-existing: {user_email} in {tenant_slug}")
        else:
            membership = TenantMembership(
                tenant_id=tenant.id,
                user_id=user.id,
            )
            session.add(membership)
            session.flush()
            summary["memberships"]["inserted"] += 1
            print(f"  [Memberships] Inserted: {user_email} in {tenant_slug}")

    # ------------------------------------------------------------------ #
    # 4. Knowledge Bases
    # ------------------------------------------------------------------ #
    kb_map: Dict[str, KnowledgeBase] = {}
    for tenant_slug, kb_name, kb_status in DEMO_KNOWLEDGE_BASES:
        tenant = tenant_map[tenant_slug]
        existing = session.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.tenant_id == tenant.id,
                KnowledgeBase.name == kb_name,
            )
        ).scalar_one_or_none()

        kb_key = f"{tenant_slug}:{kb_name}"
        if existing is not None:
            kb_map[kb_key] = existing
            summary["knowledge_bases"]["preexisting"] += 1
            print(f"  [KnowledgeBases] Pre-existing: '{kb_name}' for tenant '{tenant_slug}'")
        else:
            new_kb = KnowledgeBase(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                name=kb_name,
                status=kb_status,
            )
            session.add(new_kb)
            session.flush()
            kb_map[kb_key] = new_kb
            summary["knowledge_bases"]["inserted"] += 1
            print(f"  [KnowledgeBases] Inserted: '{kb_name}' for tenant '{tenant_slug}' (id={new_kb.id})")

    # ------------------------------------------------------------------ #
    # 5. Data Sources
    # ------------------------------------------------------------------ #
    for tenant_slug, kb_name, source_type, filename, url, ds_status in DEMO_DATA_SOURCES:
        tenant = tenant_map[tenant_slug]
        kb = kb_map[f"{tenant_slug}:{kb_name}"]

        query = select(DataSource).where(
            DataSource.tenant_id == tenant.id,
            DataSource.knowledge_base_id == kb.id,
            DataSource.source_type == source_type,
        )
        if source_type == SourceType.DOCUMENT.value:
            query = query.where(DataSource.original_filename == filename)
        else:
            query = query.where(DataSource.source_url == url)

        existing = session.execute(query).scalar_one_or_none()

        source_desc = filename if source_type == SourceType.DOCUMENT.value else url
        if existing is not None:
            summary["data_sources"]["preexisting"] += 1
            print(f"  [DataSources] Pre-existing: ({source_type}) {source_desc} in '{kb_name}'")
        else:
            new_ds = DataSource(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                knowledge_base_id=kb.id,
                source_type=source_type,
                original_filename=filename,
                source_url=url,
                storage_path=None,
                extracted_path=None,
                content_hash=None,
                status=ds_status,
                error_message=None,
            )
            session.add(new_ds)
            session.flush()
            summary["data_sources"]["inserted"] += 1
            print(f"  [DataSources] Inserted: ({source_type}) {source_desc} in '{kb_name}' (id={new_ds.id})")

    # ------------------------------------------------------------------ #
    # 6. Widget Configuration (Demo Hotel)
    # ------------------------------------------------------------------ #
    demo_tenant = tenant_map.get("demo-hotel")
    if demo_tenant:
        from app.models.widget_config import WidgetConfig
        existing_wc = session.execute(
            select(WidgetConfig).where(WidgetConfig.tenant_id == demo_tenant.id)
        ).scalar_one_or_none()
        if existing_wc is None:
            demo_wc = WidgetConfig(
                id=uuid.uuid4(),
                tenant_id=demo_tenant.id,
                website_name="Aurora Grand Hotel & Spa",
                website_url="https://demohotel.com",
                widget_key="nxg_public_demo_hotel",
                authorized_domains=["*"],
                chatbot_name="Aurora Concierge AI",
                business_name="Aurora Grand Hotel",
                welcome_message="Welcome to Aurora Grand Hotel & Spa! How can I assist you today?",
                primary_color="#4f46e5",
                chat_button_color="#4f46e5",
                position="bottom-right",
                window_width=380,
                window_height=600,
                is_active=True,
                show_sources=True,
            )
            session.add(demo_wc)
            session.flush()
            print("  [WidgetConfig] Inserted demo widget config for demo-hotel (key=nxg_public_demo_hotel)")

    return summary


def run() -> None:
    """Run the seed operation inside an atomic transaction."""
    print("=" * 60)
    print("Seeding Demo Data for Multi-Tenant Chatbot")
    print(f"Target Database: {get_sanitized_db_url()}")
    print("=" * 60)

    SessionLocal = get_session_factory()
    session = SessionLocal()
    engine = get_engine()

    try:
        with session.begin():
            summary = seed_demo_data(session)

        print("\n" + "=" * 60)
        print("Seeding Summary Report:")
        print("=" * 60)
        for entity, counts in summary.items():
            print(f"  {entity:<18}: {counts['inserted']} inserted, {counts['preexisting']} pre-existing")
        print("=" * 60)
        print("Demo data seeding completed successfully.")

    except Exception as exc:
        session.rollback()
        sanitized_url = get_sanitized_db_url()
        print(f"\n[ERROR] Demo data seeding failed on {sanitized_url}: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        session.close()
        engine.dispose()


if __name__ == "__main__":
    run()

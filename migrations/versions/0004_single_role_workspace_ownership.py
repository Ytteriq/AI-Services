"""simplify to single-role workspace permissions and explicit owner_id

Revision ID: 0004_single_role_ownership
Revises: 0003_add_monthly_usage_tracking
Create Date: 2026-12-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004_single_role_ownership"
down_revision: Union[str, None] = "0003_add_monthly_usage_tracking"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add explicit owner_id on tenants referencing users.id
    op.add_column(
        "tenants",
        sa.Column(
            "owner_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_tenants_owner_id", "tenants", ["owner_id"], unique=False)

    # 2. Backfill owner_id from existing memberships without deleting users or memberships.
    #    Prioritizes any existing 'owner' role first, then 'admin', then earliest membership.
    op.execute(
        """
        UPDATE tenants t
        SET owner_id = (
            SELECT tm.user_id
            FROM tenant_memberships tm
            WHERE tm.tenant_id = t.id
            ORDER BY
                CASE tm.role
                    WHEN 'owner' THEN 0
                    WHEN 'admin' THEN 1
                    ELSE 2
                END ASC,
                tm.created_at ASC
            LIMIT 1
        )
        WHERE t.owner_id IS NULL
        """
    )

    # 3. Safely drop obsolete role column and enum type from tenant_memberships
    op.drop_column("tenant_memberships", "role")
    op.execute("DROP TYPE IF EXISTS membership_role")


def downgrade() -> None:
    # 1. Recreate membership_role enum and role column
    membership_role = postgresql.ENUM("owner", "admin", "member", name="membership_role")
    membership_role.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "tenant_memberships",
        sa.Column(
            "role",
            sa.Enum("owner", "admin", "member", name="membership_role"),
            nullable=False,
            server_default="member",
        ),
    )

    # 2. Restore 'owner' role for workspace owners
    op.execute(
        """
        UPDATE tenant_memberships tm
        SET role = 'owner'
        FROM tenants t
        WHERE tm.tenant_id = t.id
          AND tm.user_id = t.owner_id
        """
    )

    # 3. Drop owner_id column and index
    op.drop_index("ix_tenants_owner_id", table_name="tenants")
    op.drop_column("tenants", "owner_id")

"""create company table

Revision ID: 0648aafd8360
Revises: d4e7a92c1b38
Create Date: 2026-06-16 15:18:37.881664

Creates `public.company`, the operator-dashboard registry of provisioned
tenants. One row per tenant, keyed by `tenant_id`. Lives in the shared/public
schema and is therefore owned by the schema_private (alembic_tenants) tree, not
the per-tenant default tree.

`status` is a plain VARCHAR (not a Postgres enum): the model declares it as
`Enum(CompanyStatus, native_enum=False)`, so values are validated in Python and
stored as strings — no DB-level enum type is created.

`ix_company_admin_email` is a non-unique index. A unique constraint is
intentionally omitted: a failed provisioning row plus a fresh invite for the
same admin email must be allowed to coexist.

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "0648aafd8360"
down_revision = "d4e7a92c1b38"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "company",
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("company_name", sa.String(), nullable=False),
        sa.Column("admin_email", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("tenant_id"),
        schema="public",
    )
    op.create_index(
        "ix_company_admin_email", "company", ["admin_email"], schema="public"
    )


def downgrade() -> None:
    op.drop_index("ix_company_admin_email", table_name="company", schema="public")
    op.drop_table("company", schema="public")

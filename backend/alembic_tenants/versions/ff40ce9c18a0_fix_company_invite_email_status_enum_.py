"""fix company.invite_email_status enum casing

The column is mapped as Enum(InviteEmailStatus, native_enum=False), which
SQLAlchemy stores/reads by enum NAME (uppercase, e.g. "PENDING"). The original
server_default was set to InviteEmailStatus.PENDING.value ("pending",
lowercase), so any default-filled row held a value that fails to map on read
and 500s list_companies. Normalize existing rows and fix the default.

Owned by the schema_private (alembic_tenants) tree because public.company
lives in the shared schema and is created/migrated there (see
0648aafd8360, 59a61df2c01f). The default tree runs per-tenant, where the bare
table name resolves to the tenant schema and "company" does not exist.

Revision ID: ff40ce9c18a0
Revises: 59a61df2c01f
Create Date: 2026-06-26 11:14:07.380661

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "ff40ce9c18a0"
down_revision = "59a61df2c01f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Idempotent backfill of poisoned rows. Qualify the schema explicitly to
    # match the add_column migrations in this tree.
    op.execute(
        "UPDATE public.company SET invite_email_status = 'PENDING' "
        "WHERE invite_email_status = 'pending'"
    )
    op.alter_column(
        "company",
        "invite_email_status",
        server_default="PENDING",
        schema="public",
    )


def downgrade() -> None:
    op.alter_column(
        "company",
        "invite_email_status",
        server_default="pending",
        schema="public",
    )

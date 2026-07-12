"""add company invite_email_status

Adds invite_email_status + invite_email_error to public.company so the operator
dashboard can surface whether the company-admin invite email actually sent. Both
are plain VARCHAR (the model uses Enum(..., native_enum=False)); existing rows
default to 'pending'. Owned by the schema_private (alembic_tenants) tree because
public.company lives in the shared schema.

Revision ID: 59a61df2c01f
Revises: 0648aafd8360
Create Date: 2026-06-21 21:27:31.794302

"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "59a61df2c01f"
down_revision = "0648aafd8360"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "company",
        sa.Column(
            "invite_email_status",
            sa.String(),
            nullable=False,
            server_default="pending",
        ),
        schema="public",
    )
    op.add_column(
        "company",
        sa.Column("invite_email_error", sa.String(), nullable=True),
        schema="public",
    )


def downgrade() -> None:
    op.drop_column("company", "invite_email_error", schema="public")
    op.drop_column("company", "invite_email_status", schema="public")

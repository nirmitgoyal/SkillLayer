"""add github_installs

Revision ID: 2444a3b49db4
Revises: b93680724f83
Create Date: 2026-06-14 15:53:27.380319

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op


# revision identifiers, used by Alembic.
revision = "2444a3b49db4"
down_revision = "b93680724f83"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "github_installs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("installation_id", sa.Integer(), nullable=False),
        sa.Column("account_login", sa.String(), nullable=False),
        sa.Column("account_type", sa.String(), nullable=False),
        sa.Column("target_owner", sa.String(), nullable=False),
        sa.Column("target_repo", sa.String(), nullable=False),
        sa.Column(
            "installed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("account_login", name="uq_github_installs_account_login"),
    )


def downgrade() -> None:
    op.drop_table("github_installs")

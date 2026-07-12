"""add trust packet source metadata

Revision ID: d6a2f4b8c1e3
Revises: fc9d8e7a6b5c
Create Date: 2026-05-23 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "d6a2f4b8c1e3"
down_revision = "fc9d8e7a6b5c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "trust_packet_source_snapshot_entry",
        sa.Column(
            "source_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("trust_packet_source_snapshot_entry", "source_metadata")

"""add trust packet projection run identity

Revision ID: 2b7c4d9e1f0a
Revises: e4b27f7f1d9c
Create Date: 2026-05-23 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "2b7c4d9e1f0a"
down_revision = "e4b27f7f1d9c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "trust_packet_projection_cache",
        sa.Column(
            "generation_run_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_trust_packet_projection_cache_generation_run_id",
        "trust_packet_projection_cache",
        "trust_packet_generation_run",
        ["generation_run_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.drop_constraint(
        "uq_trust_packet_projection_cache_skill_source",
        "trust_packet_projection_cache",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_trust_packet_projection_cache_skill_source_run",
        "trust_packet_projection_cache",
        ["skill_slug", "source_bundle_hash", "generation_run_id"],
    )
    op.create_index(
        "ix_trust_packet_projection_cache_generation_run_id",
        "trust_packet_projection_cache",
        ["generation_run_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_trust_packet_projection_cache_generation_run_id",
        table_name="trust_packet_projection_cache",
    )
    op.drop_constraint(
        "uq_trust_packet_projection_cache_skill_source_run",
        "trust_packet_projection_cache",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_trust_packet_projection_cache_skill_source",
        "trust_packet_projection_cache",
        ["skill_slug", "source_bundle_hash"],
    )
    op.drop_constraint(
        "fk_trust_packet_projection_cache_generation_run_id",
        "trust_packet_projection_cache",
        type_="foreignkey",
    )
    op.drop_column("trust_packet_projection_cache", "generation_run_id")

"""add candidate_skills review state machine

Revision ID: 19a712cebb7e
Revises: 2ce0e32285f9
Create Date: 2026-06-10 00:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op


# revision identifiers, used by Alembic.
revision = "19a712cebb7e"
down_revision = "2ce0e32285f9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "candidate_skills",
        sa.Column(
            "status",
            sa.String(),
            nullable=False,
            server_default="detected",
        ),
    )
    op.add_column(
        "candidate_skills",
        sa.Column(
            "status_updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.add_column(
        "candidate_skills",
        sa.Column(
            "generation_run_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.add_column(
        "candidate_skills",
        sa.Column("source_bundle_hash", sa.String(), nullable=True),
    )
    op.add_column(
        "candidate_skills",
        sa.Column("pr_url", sa.Text(), nullable=True),
    )
    op.create_foreign_key(
        "fk_candidate_skills_generation_run_id",
        "candidate_skills",
        "trust_packet_generation_run",
        ["generation_run_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_candidate_skills_generation_run_id",
        "candidate_skills",
        ["generation_run_id"],
    )
    op.create_index(
        "ix_candidate_skills_status",
        "candidate_skills",
        ["status"],
    )
    op.create_check_constraint(
        "ck_candidate_skills_status",
        "candidate_skills",
        "status IN ('detected', 'pending_generation', 'pending_pr', 'opened', "
        "'failed')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_candidate_skills_status", "candidate_skills", type_="check")
    op.drop_index("ix_candidate_skills_status", table_name="candidate_skills")
    op.drop_index(
        "ix_candidate_skills_generation_run_id", table_name="candidate_skills"
    )
    op.drop_constraint(
        "fk_candidate_skills_generation_run_id",
        "candidate_skills",
        type_="foreignkey",
    )
    op.drop_column("candidate_skills", "pr_url")
    op.drop_column("candidate_skills", "source_bundle_hash")
    op.drop_column("candidate_skills", "generation_run_id")
    op.drop_column("candidate_skills", "status_updated_at")
    op.drop_column("candidate_skills", "status")

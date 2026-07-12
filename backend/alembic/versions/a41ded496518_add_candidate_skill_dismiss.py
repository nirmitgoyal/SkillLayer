"""add candidate_skills dismiss taxonomy

Revision ID: a41ded496518
Revises: 19a712cebb7e
Create Date: 2026-06-11 00:00:00.000000

"""

import sqlalchemy as sa

from alembic import op


# revision identifiers, used by Alembic.
revision = "a41ded496518"
down_revision = "19a712cebb7e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "candidate_skills",
        sa.Column("dismissed_reason", sa.String(), nullable=True),
    )
    op.add_column(
        "candidate_skills",
        sa.Column("dismissed_notes", sa.Text(), nullable=True),
    )
    op.add_column(
        "candidate_skills",
        sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "candidate_skills",
        sa.Column("dismissed_by", sa.String(), nullable=True),
    )
    op.create_check_constraint(
        "ck_candidate_skills_dismissed_reason",
        "candidate_skills",
        "dismissed_reason IS NULL OR dismissed_reason IN "
        "('irrelevant', 'duplicate', 'wrong_policy', "
        "'conflicting_evidence', 'good_but_deferred', 'off_domain')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_candidate_skills_dismissed_reason",
        "candidate_skills",
        type_="check",
    )
    op.drop_column("candidate_skills", "dismissed_by")
    op.drop_column("candidate_skills", "dismissed_at")
    op.drop_column("candidate_skills", "dismissed_notes")
    op.drop_column("candidate_skills", "dismissed_reason")

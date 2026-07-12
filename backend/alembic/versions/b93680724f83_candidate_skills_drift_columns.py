"""candidate_skills drift columns

Revision ID: b93680724f83
Revises: a41ded496518
Create Date: 2026-06-12 02:50:46.779216

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op


# revision identifiers, used by Alembic.
revision = "b93680724f83"
down_revision = "a41ded496518"
branch_labels = None
depends_on = None


_OLD_STATUSES = "('detected', 'pending_generation', 'pending_pr', 'opened', 'failed')"
_NEW_STATUSES = (
    "('detected', 'drift_detected', 'pending_generation', "
    "'pending_pr', 'opened', 'failed')"
)


def upgrade() -> None:
    op.add_column(
        "candidate_skills",
        sa.Column(
            "drift_history",
            postgresql.JSONB(),
            nullable=False,
            server_default="[]",
        ),
    )
    op.add_column(
        "candidate_skills",
        sa.Column(
            "last_drift_checked_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.drop_constraint("ck_candidate_skills_status", "candidate_skills", type_="check")
    op.create_check_constraint(
        "ck_candidate_skills_status",
        "candidate_skills",
        f"status IN {_NEW_STATUSES}",
    )


def downgrade() -> None:
    op.drop_constraint("ck_candidate_skills_status", "candidate_skills", type_="check")
    op.create_check_constraint(
        "ck_candidate_skills_status",
        "candidate_skills",
        f"status IN {_OLD_STATUSES}",
    )
    op.drop_column("candidate_skills", "last_drift_checked_at")
    op.drop_column("candidate_skills", "drift_history")

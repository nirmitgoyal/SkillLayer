"""add candidate_skills

Revision ID: 2ce0e32285f9
Revises: 2b7c4d9e1f0a
Create Date: 2026-06-10 14:32:37.115420

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op


# revision identifiers, used by Alembic.
revision = "2ce0e32285f9"
down_revision = "2b7c4d9e1f0a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "candidate_skills",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("cluster_hash", sa.String(), nullable=False),
        sa.Column("channel_id", sa.String(), nullable=True),
        sa.Column("channel_name", sa.String(), nullable=True),
        sa.Column("workspace_domain", sa.String(), nullable=True),
        sa.Column(
            "documents_considered",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("skill_slug", sa.String(), nullable=False),
        sa.Column("skill_summary", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column(
            "member_candidate_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column(
            "evidence_refs",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column(
            "candidate_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "detected_at",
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
        sa.UniqueConstraint("cluster_hash", name="uq_candidate_skills_cluster_hash"),
    )


def downgrade() -> None:
    op.drop_table("candidate_skills")

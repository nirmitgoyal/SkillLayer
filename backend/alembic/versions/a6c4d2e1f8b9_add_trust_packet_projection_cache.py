"""add trust packet projection cache

Revision ID: a6c4d2e1f8b9
Revises: f41b7a9c2d63
Create Date: 2026-05-19 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "a6c4d2e1f8b9"
down_revision = "f41b7a9c2d63"
branch_labels = None
depends_on = None

TRUST_PACKET_PROJECTION_CHECK_STATUS_VALUES = (
    "passed",
    "failed",
    "pending",
    "stale",
    "unavailable",
)
TRUST_PACKET_PROJECTION_PUBLISH_STATE_VALUES = (
    "created",
    "updated",
    "stale_head",
    "locked",
    "unsafe_pr_url",
    "permission_denied",
    "app_uninstalled",
    "actions_disabled",
    "rate_limited",
    "pr_closed",
    "pr_merged",
    "branch_deleted",
    "repo_moved",
    "pr_inaccessible",
    "check_stale",
)
TRUST_PACKET_PROJECTION_GENERATION_STATUS_VALUES = (
    "queued",
    "running",
    "cancel_requested",
    "cancelled",
    "succeeded",
    "failed",
    "deadline_exceeded",
)


def _sql_string_values(values: tuple[str, ...]) -> str:
    return "(" + ", ".join(repr(value) for value in values) + ")"


def upgrade() -> None:
    op.create_table(
        "trust_packet_projection_cache",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("skill_slug", sa.String(), nullable=False),
        sa.Column("source_bundle_hash", sa.String(), nullable=False),
        sa.Column("artifact_root", sa.Text(), nullable=False),
        sa.Column("github_target_owner", sa.String(), nullable=False),
        sa.Column("github_target_repo", sa.String(), nullable=False),
        sa.Column("pr_url", sa.Text(), nullable=True),
        sa.Column("pr_head_sha", sa.String(), nullable=True),
        sa.Column("validated_head_sha", sa.String(), nullable=True),
        sa.Column("check_status", sa.String(), nullable=False),
        sa.Column("publish_state", sa.String(), nullable=False),
        sa.Column("generation_status", sa.String(), nullable=True),
        sa.Column("github_unavailable", sa.Boolean(), nullable=False),
        sa.Column("last_refreshed_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "skill_slug",
            "source_bundle_hash",
            name="uq_trust_packet_projection_cache_skill_source",
        ),
        sa.CheckConstraint(
            "check_status IN "
            f"{_sql_string_values(TRUST_PACKET_PROJECTION_CHECK_STATUS_VALUES)}",
            name="ck_trust_packet_projection_cache_check_status",
        ),
        sa.CheckConstraint(
            "publish_state IN "
            f"{_sql_string_values(TRUST_PACKET_PROJECTION_PUBLISH_STATE_VALUES)}",
            name="ck_trust_packet_projection_cache_publish_state",
        ),
        sa.CheckConstraint(
            "generation_status IS NULL OR generation_status IN "
            f"{_sql_string_values(TRUST_PACKET_PROJECTION_GENERATION_STATUS_VALUES)}",
            name="ck_trust_packet_projection_cache_generation_status",
        ),
    )
    op.create_index(
        "ix_trust_packet_projection_cache_skill_slug",
        "trust_packet_projection_cache",
        ["skill_slug"],
        unique=False,
    )
    op.create_index(
        "ix_trust_packet_projection_cache_skill_refresh",
        "trust_packet_projection_cache",
        ["skill_slug", "last_refreshed_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_trust_packet_projection_cache_skill_refresh",
        table_name="trust_packet_projection_cache",
    )
    op.drop_index(
        "ix_trust_packet_projection_cache_skill_slug",
        table_name="trust_packet_projection_cache",
    )
    op.drop_table("trust_packet_projection_cache")

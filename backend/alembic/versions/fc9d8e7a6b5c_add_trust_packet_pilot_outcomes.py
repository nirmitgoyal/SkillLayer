"""add trust packet pilot outcomes

Revision ID: fc9d8e7a6b5c
Revises: a6c4d2e1f8b9
Create Date: 2026-05-20 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "fc9d8e7a6b5c"
down_revision = "a6c4d2e1f8b9"
branch_labels = None
depends_on = None


def _sql_string_values(values: tuple[str, ...]) -> str:
    return "(" + ", ".join(repr(value) for value in values) + ")"


CHECK_STATUS_VALUES = ("passed", "failed", "pending", "stale", "unavailable")
REVIEWER_DECISION_VALUES = ("merged", "rejected", "changes_requested")
GITHUB_MERGE_STATE_VALUES = ("merged", "closed_unmerged", "open")
BLOCKER_STATE_VALUES = ("none", "blocked", "needs_source", "validation_failed", "stale")
RUNTIME_TEST_STATUS_VALUES = ("passed", "failed", "blocked", "not_run")


def upgrade() -> None:
    op.create_table(
        "trust_packet_pilot_outcome",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("skill_slug", sa.String(), nullable=False),
        sa.Column("source_bundle_hash", sa.String(), nullable=False),
        sa.Column("pr_url", sa.Text(), nullable=False),
        sa.Column("pr_head_sha", sa.String(), nullable=False),
        sa.Column("validated_head_sha", sa.String(), nullable=False),
        sa.Column("check_status", sa.String(), nullable=False),
        sa.Column("reviewer_email", sa.String(), nullable=False),
        sa.Column("reviewer_decision", sa.String(), nullable=False),
        sa.Column("github_merge_state", sa.String(), nullable=False),
        sa.Column("blocker_state", sa.String(), nullable=False),
        sa.Column("runtime_profile", sa.String(), nullable=False),
        sa.Column("runtime_test_status", sa.String(), nullable=False),
        sa.Column("runtime_test_owner", sa.String(), nullable=False),
        sa.Column("runtime_test_notes", sa.Text(), nullable=False),
        sa.Column("recorded_by", sa.String(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "source_bundle_hash ~ '^sha256:[a-f0-9]{64}$'",
            name="ck_trust_packet_pilot_outcome_source_bundle_hash",
        ),
        sa.CheckConstraint(
            f"check_status IN {_sql_string_values(CHECK_STATUS_VALUES)}",
            name="ck_trust_packet_pilot_outcome_check_status",
        ),
        sa.CheckConstraint(
            f"reviewer_decision IN {_sql_string_values(REVIEWER_DECISION_VALUES)}",
            name="ck_trust_packet_pilot_outcome_reviewer_decision",
        ),
        sa.CheckConstraint(
            f"github_merge_state IN {_sql_string_values(GITHUB_MERGE_STATE_VALUES)}",
            name="ck_trust_packet_pilot_outcome_github_merge_state",
        ),
        sa.CheckConstraint(
            f"blocker_state IN {_sql_string_values(BLOCKER_STATE_VALUES)}",
            name="ck_trust_packet_pilot_outcome_blocker_state",
        ),
        sa.CheckConstraint(
            f"runtime_test_status IN {_sql_string_values(RUNTIME_TEST_STATUS_VALUES)}",
            name="ck_trust_packet_pilot_outcome_runtime_test_status",
        ),
    )
    op.create_index(
        "ix_trust_packet_pilot_outcome_skill_slug",
        "trust_packet_pilot_outcome",
        ["skill_slug"],
        unique=False,
    )
    op.create_index(
        "ix_trust_packet_pilot_outcome_skill_recorded",
        "trust_packet_pilot_outcome",
        ["skill_slug", "recorded_at"],
        unique=False,
    )
    op.create_index(
        "ix_trust_packet_pilot_outcome_latest_lookup",
        "trust_packet_pilot_outcome",
        [
            "skill_slug",
            sa.text("recorded_at DESC"),
            sa.text("created_at DESC"),
            sa.text("id DESC"),
        ],
        unique=False,
    )

    op.create_table(
        "trust_packet_reviewed_import_gate",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pilot_outcome_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("skill_slug", sa.String(), nullable=False),
        sa.Column("source_bundle_hash", sa.String(), nullable=False),
        sa.Column("installable_skill_slug", sa.String(), nullable=False),
        sa.Column("imported_by", sa.String(), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["pilot_outcome_id"],
            ["trust_packet_pilot_outcome.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "source_bundle_hash ~ '^sha256:[a-f0-9]{64}$'",
            name="ck_trust_packet_reviewed_import_gate_source_bundle_hash",
        ),
        sa.UniqueConstraint("pilot_outcome_id"),
        sa.UniqueConstraint(
            "skill_slug",
            "source_bundle_hash",
            name="uq_trust_packet_reviewed_import_gate_skill_source",
        ),
    )
    op.create_index(
        "ix_trust_packet_reviewed_import_gate_skill_slug",
        "trust_packet_reviewed_import_gate",
        ["skill_slug"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_trust_packet_reviewed_import_gate_skill_slug",
        table_name="trust_packet_reviewed_import_gate",
    )
    op.drop_table("trust_packet_reviewed_import_gate")
    op.drop_index(
        "ix_trust_packet_pilot_outcome_latest_lookup",
        table_name="trust_packet_pilot_outcome",
    )
    op.drop_index(
        "ix_trust_packet_pilot_outcome_skill_recorded",
        table_name="trust_packet_pilot_outcome",
    )
    op.drop_index(
        "ix_trust_packet_pilot_outcome_skill_slug",
        table_name="trust_packet_pilot_outcome",
    )
    op.drop_table("trust_packet_pilot_outcome")

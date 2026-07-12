"""add trust packet generation runs

Revision ID: f41b7a9c2d63
Revises: f30b8c3d2a41
Create Date: 2026-05-18 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "f41b7a9c2d63"
down_revision = "f30b8c3d2a41"
branch_labels = None
depends_on = None

TRUST_PACKET_GENERATION_STATUS_VALUES = (
    "queued",
    "running",
    "cancel_requested",
    "cancelled",
    "succeeded",
    "failed",
    "deadline_exceeded",
)
TRUST_PACKET_RETRY_CLASSIFICATION_VALUES = (
    "retryable",
    "terminal",
)


def _sql_string_values(values: tuple[str, ...]) -> str:
    return "(" + ", ".join(repr(value) for value in values) + ")"


def upgrade() -> None:
    op.create_table(
        "trust_packet_generation_run",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("skill_slug", sa.String(), nullable=False),
        sa.Column("source_bundle_hash", sa.String(), nullable=False),
        sa.Column("idempotency_key", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("retry_classification", sa.String(), nullable=True),
        sa.Column(
            "request_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("artifact_root", sa.Text(), nullable=False),
        sa.Column("owner_token", sa.String(), nullable=True),
        sa.Column("lock_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("internal_deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("terminal_error_code", sa.String(), nullable=True),
        sa.Column("terminal_error_message", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(), nullable=False),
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
        sa.CheckConstraint(
            f"status IN {_sql_string_values(TRUST_PACKET_GENERATION_STATUS_VALUES)}",
            name="ck_trust_packet_generation_run_status",
        ),
        sa.CheckConstraint(
            "retry_classification IS NULL OR retry_classification IN "
            f"{_sql_string_values(TRUST_PACKET_RETRY_CLASSIFICATION_VALUES)}",
            name="ck_trust_packet_generation_run_retry_classification",
        ),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index(
        "ix_trust_packet_generation_run_skill_slug",
        "trust_packet_generation_run",
        ["skill_slug"],
        unique=False,
    )
    op.create_index(
        "ix_trust_packet_generation_run_skill_source",
        "trust_packet_generation_run",
        ["skill_slug", "source_bundle_hash"],
        unique=False,
    )

    op.create_table(
        "trust_packet_generation_checkpoint",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("percent", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["trust_packet_generation_run.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "percent >= 0 AND percent <= 100",
            name="ck_trust_packet_generation_checkpoint_percent_range",
        ),
    )
    op.create_index(
        "ix_trust_packet_generation_checkpoint_run_id",
        "trust_packet_generation_checkpoint",
        ["run_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_trust_packet_generation_checkpoint_run_id",
        table_name="trust_packet_generation_checkpoint",
    )
    op.drop_table("trust_packet_generation_checkpoint")
    op.drop_index(
        "ix_trust_packet_generation_run_skill_source",
        table_name="trust_packet_generation_run",
    )
    op.drop_index(
        "ix_trust_packet_generation_run_skill_slug",
        table_name="trust_packet_generation_run",
    )
    op.drop_table("trust_packet_generation_run")

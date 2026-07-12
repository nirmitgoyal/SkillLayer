"""add trust packet source snapshots

Revision ID: f30b8c3d2a41
Revises: c7bf5721733e, e4ed20ddae7c
Create Date: 2026-05-18 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "f30b8c3d2a41"
down_revision = ("c7bf5721733e", "e4ed20ddae7c")
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "trust_packet_source_snapshot",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("skill_slug", sa.String(), nullable=False),
        sa.Column("source_bundle_hash", sa.String(), nullable=False),
        sa.Column("approved_by", sa.String(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "skill_slug",
            "source_bundle_hash",
            name="uq_trust_packet_source_snapshot_skill_hash",
        ),
    )
    op.create_index(
        "ix_trust_packet_source_snapshot_skill_slug",
        "trust_packet_source_snapshot",
        ["skill_slug"],
        unique=False,
    )

    op.create_table(
        "trust_packet_source_snapshot_entry",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("snapshot_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_id", sa.String(), nullable=False),
        sa.Column("source_type", sa.String(), nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=True),
        sa.Column("connector_id", sa.Integer(), nullable=True),
        sa.Column("credential_id", sa.Integer(), nullable=True),
        sa.Column("document_id", sa.String(), nullable=False),
        sa.Column("chunk_id", sa.Integer(), nullable=True),
        sa.Column("chunk_version", sa.String(), nullable=False),
        sa.Column("content_hash", sa.String(), nullable=False),
        sa.Column(
            "acl_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "allowed_data_points",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("approved_excerpt", sa.Text(), nullable=False),
        sa.Column("approved_excerpt_hash", sa.String(), nullable=False),
        sa.Column("approved_by", sa.String(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["snapshot_id"],
            ["trust_packet_source_snapshot.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "snapshot_id",
            "source_id",
            name="uq_trust_packet_source_snapshot_entry_source",
        ),
    )
    op.create_index(
        "ix_trust_packet_source_snapshot_entry_snapshot_id",
        "trust_packet_source_snapshot_entry",
        ["snapshot_id"],
        unique=False,
    )
    op.create_index(
        "ix_trust_packet_source_snapshot_entry_document",
        "trust_packet_source_snapshot_entry",
        ["snapshot_id", "document_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_trust_packet_source_snapshot_entry_document",
        table_name="trust_packet_source_snapshot_entry",
    )
    op.drop_index(
        "ix_trust_packet_source_snapshot_entry_snapshot_id",
        table_name="trust_packet_source_snapshot_entry",
    )
    op.drop_table("trust_packet_source_snapshot_entry")
    op.drop_index(
        "ix_trust_packet_source_snapshot_skill_slug",
        table_name="trust_packet_source_snapshot",
    )
    op.drop_table("trust_packet_source_snapshot")

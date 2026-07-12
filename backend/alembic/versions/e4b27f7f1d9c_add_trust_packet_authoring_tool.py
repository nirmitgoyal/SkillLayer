"""add trust packet authoring tool

Revision ID: e4b27f7f1d9c
Revises: d6a2f4b8c1e3
Create Date: 2026-05-23 18:50:00.000000

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "e4b27f7f1d9c"
down_revision = "d6a2f4b8c1e3"
branch_labels = None
depends_on = None


TRUST_PACKET_AUTHORING_TOOL = {
    "name": "trust_packet_authoring",
    "display_name": "Trust Packet Authoring",
    "description": (
        "Review or resolve the current authoring status for the "
        "'send_discount_offer' trust-packet workflow using an approved source "
        "bundle hash or explicit approved Slack message references."
    ),
    "in_code_tool_id": "TrustPacketAuthoringTool",
    "enabled": True,
}


def upgrade() -> None:
    conn = op.get_bind()

    existing = conn.execute(
        sa.text("SELECT id FROM tool WHERE in_code_tool_id = :in_code_tool_id"),
        {"in_code_tool_id": TRUST_PACKET_AUTHORING_TOOL["in_code_tool_id"]},
    ).fetchone()

    if existing:
        conn.execute(
            sa.text("""
                UPDATE tool
                SET name = :name,
                    display_name = :display_name,
                    description = :description,
                    enabled = :enabled
                WHERE in_code_tool_id = :in_code_tool_id
                """),
            TRUST_PACKET_AUTHORING_TOOL,
        )
        tool_id = existing[0]
    else:
        result = conn.execute(
            sa.text("""
                INSERT INTO tool (name, display_name, description, in_code_tool_id, enabled)
                VALUES (:name, :display_name, :description, :in_code_tool_id, :enabled)
                RETURNING id
                """),
            TRUST_PACKET_AUTHORING_TOOL,
        )
        tool_id = result.scalar_one()

    conn.execute(
        sa.text("""
            INSERT INTO persona__tool (persona_id, tool_id)
            VALUES (0, :tool_id)
            ON CONFLICT DO NOTHING
            """),
        {"tool_id": tool_id},
    )


def downgrade() -> None:
    conn = op.get_bind()
    in_code_tool_id = TRUST_PACKET_AUTHORING_TOOL["in_code_tool_id"]

    conn.execute(
        sa.text("""
            DELETE FROM persona__tool
            WHERE tool_id IN (
                SELECT id FROM tool WHERE in_code_tool_id = :in_code_tool_id
            )
            """),
        {"in_code_tool_id": in_code_tool_id},
    )

    conn.execute(
        sa.text("DELETE FROM tool WHERE in_code_tool_id = :in_code_tool_id"),
        {"in_code_tool_id": in_code_tool_id},
    )

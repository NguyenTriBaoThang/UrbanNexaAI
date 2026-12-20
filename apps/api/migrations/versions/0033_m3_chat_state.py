"""Add M3 stateful chat conversations and controlled user preferences tables.

Revision ID: 0033_m3_chat_state
Revises: 0032_geo_catalog_boundaries
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa

revision = "0033_m3_chat_state"
down_revision = "0032_geo_catalog_boundaries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_conversations",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("request_revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("extracted_slots", sa.JSON(), nullable=False),
        sa.Column("structured_request", sa.JSON(), nullable=True),
        sa.Column("selected_poi_id", sa.String(length=64), nullable=True),
        sa.Column("selected_entrance_id", sa.String(length=64), nullable=True),
        sa.Column("selected_plan_id", sa.String(length=64), nullable=True),
        sa.Column("selected_plan_version", sa.Integer(), nullable=True),
        sa.Column("completed_stop_ids", sa.JSON(), nullable=False),
        sa.Column("active_previews", sa.JSON(), nullable=False),
        sa.Column("pending_edit", sa.JSON(), nullable=True),
        sa.Column("turns", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_chat_conversations_user_expires", "chat_conversations", ["user_id", "expires_at"])

    op.create_table(
        "chat_user_preferences",
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("opt_out", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("preferred_intents", sa.JSON(), nullable=False),
        sa.Column("must_tags", sa.JSON(), nullable=False),
        sa.Column("prefer_tags", sa.JSON(), nullable=False),
        sa.Column("dietary_tags", sa.JSON(), nullable=False),
        sa.Column("require_wheelchair", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("default_travel_mode", sa.String(length=24), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("chat_user_preferences")
    op.drop_index("ix_chat_conversations_user_expires", table_name="chat_conversations")
    op.drop_table("chat_conversations")

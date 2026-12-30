"""Places without a write-up, hand-written itineraries, and the assistant's trace.

Revision ID: 0037_assistant
Revises: 0036_stop_pricing
Create Date: 2026-12-28
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0037_assistant"
down_revision = "0036_stop_pricing"
branch_labels = None
depends_on = None

JSON_DOC = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    with op.batch_alter_table("place_insights") as batch:
        batch.alter_column("summary", existing_type=sa.Text(), nullable=True)
        batch.alter_column("latest_month", existing_type=sa.String(7), nullable=True)
    op.add_column("place_insights", sa.Column("keywords", JSON_DOC, nullable=False, server_default="[]"))
    op.add_column("place_insights", sa.Column("outdoor", sa.Boolean(), nullable=True))
    op.add_column("trip_places", sa.Column("price_basis", sa.String(16), nullable=True))
    op.add_column("trip_places", sa.Column("hours_known", sa.Boolean(), nullable=True))
    op.add_column("trip_places", sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_table(
        "curated_itineraries",
        sa.Column("key", sa.String(80), primary_key=True),
        sa.Column("data", JSON_DOC, nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "assistant_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column("guest_key", sa.String(64), nullable=True, index=True),
        sa.Column("trip_id", sa.Integer(), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("steps", JSON_DOC, nullable=False),
        sa.Column("model", sa.String(120), nullable=True),
        sa.Column("tokens_in", sa.Integer(), nullable=False),
        sa.Column("tokens_out", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )


def downgrade() -> None:
    op.drop_table("assistant_runs")
    op.drop_table("curated_itineraries")
    for column in ("active", "hours_known", "price_basis"):
        op.drop_column("trip_places", column)
    op.drop_column("place_insights", "outdoor")
    op.drop_column("place_insights", "keywords")
    month = "strftime('%Y-%m', generated_at)" if op.get_bind().dialect.name == "sqlite" else "to_char(generated_at, 'YYYY-MM')"
    op.execute(f"UPDATE place_insights SET latest_month = {month} WHERE latest_month IS NULL")
    op.execute("UPDATE place_insights SET summary = '' WHERE summary IS NULL")
    with op.batch_alter_table("place_insights") as batch:
        batch.alter_column("latest_month", existing_type=sa.String(7), nullable=False)
        batch.alter_column("summary", existing_type=sa.Text(), nullable=False)

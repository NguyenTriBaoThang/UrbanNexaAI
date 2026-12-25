"""Add the place_insights table (visitor stories, one row per POI).

Revision ID: 0035_place_insights
Revises: 0034_merge_twin_chat
Create Date: 2026-12-25
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0035_place_insights"
down_revision = "0034_merge_twin_chat"
branch_labels = None
depends_on = None

JSON_DOC = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "place_insights",
        sa.Column("poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("source_key", sa.String(length=128), nullable=False, unique=True),
        sa.Column("area", sa.String(length=120), nullable=False),
        sa.Column("roles", JSON_DOC, nullable=False),
        sa.Column("labels", JSON_DOC, nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("tips", JSON_DOC, nullable=False),
        sa.Column("cautions", JSON_DOC, nullable=False),
        sa.Column("people_count", sa.Integer(), nullable=False),
        sa.Column("latest_month", sa.String(length=7), nullable=False),
        sa.Column("position", JSON_DOC, nullable=False),
        sa.Column("diet_note", sa.Text(), nullable=True),
        sa.Column("poi_values", JSON_DOC, nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_poi", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    # Without the table nothing marks these places as visitor stories, and the older code would schedule them.
    # Importing the bundle again after an upgrade takes them back. An administrator vouched for the verified ones.
    pois = sa.table("pois", sa.column("stable_key"), sa.column("verification_status"), sa.column("catalog_status"))
    op.execute(
        pois.update()
        .where(pois.c.stable_key.like("insight:%"), pois.c.verification_status != "verified")
        .values(catalog_status="archived")
    )
    op.drop_table("place_insights")

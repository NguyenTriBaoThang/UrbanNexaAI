"""Photos of places, and what a trip shows about a place besides its description.

Revision ID: 0038_place_photos
Revises: 0037_assistant
Create Date: 2026-12-28
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0038_place_photos"
down_revision = "0037_assistant"
branch_labels = None
depends_on = None

JSON_DOC = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column("place_insights", sa.Column("photos", JSON_DOC, nullable=False, server_default="[]"))
    op.add_column("trip_places", sa.Column("details", JSON_DOC, nullable=False, server_default="{}"))


def downgrade() -> None:
    op.drop_column("trip_places", "details")
    op.drop_column("place_insights", "photos")

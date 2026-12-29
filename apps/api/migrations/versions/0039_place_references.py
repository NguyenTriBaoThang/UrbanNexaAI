"""A short introduction of a place and the pages it rests on.

Revision ID: 0039_place_references
Revises: 0038_place_photos
Create Date: 2026-12-29
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0039_place_references"
down_revision = "0038_place_photos"
branch_labels = None
depends_on = None

JSON_DOC = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column("place_insights", sa.Column("reference", JSON_DOC, nullable=False, server_default="{}"))


def downgrade() -> None:
    op.drop_column("place_insights", "reference")

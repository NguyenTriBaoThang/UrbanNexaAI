"""Record how a stop was priced, the approved ticket price and the values a source proposes.

Revision ID: 0036_stop_pricing
Revises: 0035_place_insights
Create Date: 2026-12-25
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0036_stop_pricing"
down_revision = "0035_place_insights"
branch_labels = None
depends_on = None

JSON_DOC = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column("itinerary_stops", sa.Column("cost_basis", sa.String(length=16), nullable=True))
    op.add_column("itinerary_stops", sa.Column("price_level", sa.String(length=16), nullable=True))
    op.add_column("pois", sa.Column("ticket_price_vnd", sa.BigInteger(), nullable=True))
    op.add_column("evidence", sa.Column("proposed_values", JSON_DOC, nullable=True))


def downgrade() -> None:
    op.drop_column("evidence", "proposed_values")
    op.drop_column("pois", "ticket_price_vnd")
    op.drop_column("itinerary_stops", "price_level")
    op.drop_column("itinerary_stops", "cost_basis")

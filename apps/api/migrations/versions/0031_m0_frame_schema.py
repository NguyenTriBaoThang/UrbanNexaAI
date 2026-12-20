"""M0-20 canonical frame schema: stable POI key, H3 R9, entrances, footprints, stop_type/nullable slot, legs, versions.

Revision ID: 0031_m0_frame_schema
Revises: 0030_quote_channel_msg
"""

import sqlalchemy as sa
from alembic import op

from app.db.spatial import MultiPolygonGeometry, PointGeometry

revision = "0031_m0_frame_schema"
down_revision = "0030_quote_channel_msg"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    with op.batch_alter_table("pois") as batch:
        batch.add_column(sa.Column("stable_key", sa.String(length=120), nullable=True))
        batch.add_column(sa.Column("h3_r9", sa.String(length=15), nullable=True))
        batch.add_column(sa.Column("data_version", sa.String(length=64), nullable=False, server_default="v1"))
        batch.create_unique_constraint("uq_pois_stable_key", ["stable_key"])
    op.create_index("ix_pois_h3_r9", "pois", ["h3_r9"], unique=False)

    op.create_table(
        "poi_entrances",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("access_type", sa.String(length=32), nullable=False, server_default="main"),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("geom", PointGeometry(), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "access_type IN ('main', 'pedestrian', 'dropoff', 'wheelchair', 'ticket_gate')",
            name="ck_poi_entrances_access_type",
        ),
    )
    op.create_index("ix_poi_entrances_poi_id", "poi_entrances", ["poi_id"], unique=False)
    if is_postgres:
        op.execute("CREATE INDEX IF NOT EXISTS ix_poi_entrances_geom ON poi_entrances USING GIST (geom)")

    op.create_table(
        "poi_footprints",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), nullable=False),
        sa.Column("geom", MultiPolygonGeometry(), nullable=False),
        sa.Column("height_m", sa.Float(), nullable=True),
        sa.Column("levels", sa.Integer(), nullable=True),
        sa.Column("glb_model_id", sa.String(length=64), nullable=True),
        sa.Column("source_ref", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_poi_footprints_poi_id", "poi_footprints", ["poi_id"], unique=False)
    if is_postgres:
        op.execute("CREATE INDEX IF NOT EXISTS ix_poi_footprints_geom ON poi_footprints USING GIST (geom)")

    existing_itinerary_cols = {col["name"] for col in sa.inspect(bind).get_columns("itineraries")}
    missing_itinerary_cols = [
        col
        for col in ("data_version", "network_version")
        if col not in existing_itinerary_cols
    ]
    if missing_itinerary_cols:
        with op.batch_alter_table("itineraries") as batch:
            for col in missing_itinerary_cols:
                batch.add_column(sa.Column(col, sa.String(length=64), nullable=False, server_default="v1"))

    existing_version_cols = {col["name"] for col in sa.inspect(bind).get_columns("itinerary_versions")}
    missing_version_cols = [
        col
        for col in ("data_version", "network_version")
        if col not in existing_version_cols
    ]
    if missing_version_cols:
        with op.batch_alter_table("itinerary_versions") as batch:
            for col in missing_version_cols:
                batch.add_column(sa.Column(col, sa.String(length=64), nullable=False, server_default="v1"))

    with op.batch_alter_table("itinerary_stops") as batch:
        batch.add_column(sa.Column("stop_type", sa.String(length=32), nullable=False, server_default="experience_slot"))
        batch.add_column(sa.Column("entrance_id", sa.String(length=36), nullable=True))
        batch.alter_column("experience_id", existing_type=sa.String(length=36), nullable=True)
        batch.alter_column("slot_id", existing_type=sa.String(length=36), nullable=True)
        batch.create_foreign_key(
            "fk_itinerary_stops_entrance_id_poi_entrances",
            "poi_entrances",
            ["entrance_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_check_constraint(
            "ck_itinerary_stops_stop_type",
            "stop_type IN ('experience_slot', 'poi_visit', 'transit_waypoint')",
        )
        batch.create_check_constraint(
            "ck_itinerary_stops_slot_required",
            "stop_type != 'experience_slot' OR (slot_id IS NOT NULL AND experience_id IS NOT NULL)",
        )
    op.create_index("ix_itinerary_stops_entrance_id", "itinerary_stops", ["entrance_id"], unique=False)

    op.create_table(
        "itinerary_legs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "itinerary_id", sa.String(length=36), sa.ForeignKey("itineraries.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("itinerary_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("leg_order", sa.Integer(), nullable=False),
        sa.Column(
            "from_stop_id",
            sa.String(length=36),
            sa.ForeignKey("itinerary_stops.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "to_stop_id",
            sa.String(length=36),
            sa.ForeignKey("itinerary_stops.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "from_entrance_id",
            sa.String(length=36),
            sa.ForeignKey("poi_entrances.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "to_entrance_id",
            sa.String(length=36),
            sa.ForeignKey("poi_entrances.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("travel_mode", sa.String(length=24), nullable=False, server_default="driving"),
        sa.Column("departure_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("distance_m", sa.Integer(), nullable=True),
        sa.Column("duration_s", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="ok"),
        sa.Column("polyline", sa.Text(), nullable=True),
        sa.Column("data_version", sa.String(length=64), nullable=False, server_default="v1"),
        sa.Column("network_version", sa.String(length=64), nullable=False, server_default="v1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("itinerary_id", "itinerary_version", "leg_order", name="uq_itinerary_leg_version_order"),
        sa.CheckConstraint("from_stop_id != to_stop_id", name="ck_itinerary_legs_distinct_stops"),
        sa.CheckConstraint("distance_m IS NULL OR distance_m >= 0", name="ck_itinerary_legs_distance_non_neg"),
        sa.CheckConstraint("duration_s IS NULL OR duration_s >= 0", name="ck_itinerary_legs_duration_non_neg"),
        sa.CheckConstraint("status IN ('ok', 'fallback_haversine', 'unavailable')", name="ck_itinerary_legs_status"),
    )
    op.create_index("ix_itinerary_legs_itinerary_id", "itinerary_legs", ["itinerary_id"], unique=False)
    op.create_index("ix_itinerary_legs_from_stop_id", "itinerary_legs", ["from_stop_id"], unique=False)
    op.create_index("ix_itinerary_legs_to_stop_id", "itinerary_legs", ["to_stop_id"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    op.drop_index("ix_itinerary_legs_to_stop_id", table_name="itinerary_legs")
    op.drop_index("ix_itinerary_legs_from_stop_id", table_name="itinerary_legs")
    op.drop_index("ix_itinerary_legs_itinerary_id", table_name="itinerary_legs")
    op.drop_table("itinerary_legs")

    null_stops = bind.execute(
        sa.text("SELECT 1 FROM itinerary_stops WHERE experience_id IS NULL OR slot_id IS NULL LIMIT 1")
    ).first()
    if null_stops:
        raise RuntimeError("Cannot downgrade 0031_m0_frame_schema with NULL slot_id or experience_id rows.")

    op.drop_index("ix_itinerary_stops_entrance_id", table_name="itinerary_stops")
    with op.batch_alter_table("itinerary_stops") as batch:
        batch.drop_constraint("ck_itinerary_stops_slot_required", type_="check")
        batch.drop_constraint("ck_itinerary_stops_stop_type", type_="check")
        batch.drop_constraint("fk_itinerary_stops_entrance_id_poi_entrances", type_="foreignkey")
        batch.alter_column("slot_id", existing_type=sa.String(length=36), nullable=False)
        batch.alter_column("experience_id", existing_type=sa.String(length=36), nullable=False)
        batch.drop_column("entrance_id")
        batch.drop_column("stop_type")

    with op.batch_alter_table("itinerary_versions") as batch:
        batch.drop_column("network_version")
        batch.drop_column("data_version")

    with op.batch_alter_table("itineraries") as batch:
        batch.drop_column("network_version")
        batch.drop_column("data_version")

    if is_postgres:
        op.execute("DROP INDEX IF EXISTS ix_poi_footprints_geom")
    op.drop_index("ix_poi_footprints_poi_id", table_name="poi_footprints")
    op.drop_table("poi_footprints")

    if is_postgres:
        op.execute("DROP INDEX IF EXISTS ix_poi_entrances_geom")
    op.drop_index("ix_poi_entrances_poi_id", table_name="poi_entrances")
    op.drop_table("poi_entrances")

    op.drop_index("ix_pois_h3_r9", table_name="pois")
    with op.batch_alter_table("pois") as batch:
        batch.drop_constraint("uq_pois_stable_key", type_="unique")
        batch.drop_column("data_version")
        batch.drop_column("h3_r9")
        batch.drop_column("stable_key")

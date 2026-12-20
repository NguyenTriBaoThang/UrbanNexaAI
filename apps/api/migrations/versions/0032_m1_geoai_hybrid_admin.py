"""M1 GeoAI catalog, multi-resolution H3, administrative boundaries, hybrid lookup, dedup & MapOps.

Revision ID: 0032_m1_geoai_hybrid_admin
Revises: 0031_m0_frame_schema
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from app.db.spatial import MultiPolygonGeometry

revision = "0032_m1_geoai_hybrid_admin"
down_revision = "0031_m0_frame_schema"
branch_labels = None
depends_on = None

JSON_DOC = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    is_postgres = bind.dialect.name == "postgresql"
    existing_tables = set(inspector.get_table_names())

    if "administrative_units" not in existing_tables:
        op.create_table(
            "administrative_units",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("code", sa.String(length=32), nullable=False),
            sa.Column("name", sa.String(length=180), nullable=False),
            sa.Column("normalized_name", sa.String(length=180), nullable=False, server_default=""),
            sa.Column("level", sa.String(length=24), nullable=False),
            sa.Column(
                "parent_id",
                sa.String(length=36),
                sa.ForeignKey("administrative_units.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="active"),
            sa.Column("valid_from", sa.Date(), nullable=True),
            sa.Column("valid_to", sa.Date(), nullable=True),
            sa.Column("source_name", sa.String(length=160), nullable=False, server_default="vn_admin_pilot"),
            sa.Column("source_url", sa.String(length=500), nullable=True),
            sa.Column("metadata_json", JSON_DOC, nullable=False, server_default=sa.text("'{}'")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("code", "valid_from", name="uq_admin_units_code_valid_from"),
            sa.CheckConstraint("level IN ('province', 'district', 'ward')", name="ck_admin_units_level"),
            sa.CheckConstraint("status IN ('active', 'historical', 'merged')", name="ck_admin_units_status"),
        )
        op.create_index("ix_administrative_units_code", "administrative_units", ["code"], unique=False)
        op.create_index("ix_administrative_units_name", "administrative_units", ["name"], unique=False)
        op.create_index(
            "ix_administrative_units_normalized_name", "administrative_units", ["normalized_name"], unique=False
        )
        op.create_index("ix_administrative_units_level", "administrative_units", ["level"], unique=False)
        op.create_index("ix_administrative_units_parent_id", "administrative_units", ["parent_id"], unique=False)

    if "administrative_boundaries" not in existing_tables:
        op.create_table(
            "administrative_boundaries",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column(
                "admin_unit_id",
                sa.String(length=36),
                sa.ForeignKey("administrative_units.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("boundary_version", sa.String(length=64), nullable=False),
            sa.Column("geom", MultiPolygonGeometry(), nullable=False),
            sa.Column("geojson", JSON_DOC, nullable=False, server_default=sa.text("'{}'")),
            sa.Column("bbox_min_lat", sa.Float(), nullable=False),
            sa.Column("bbox_min_lon", sa.Float(), nullable=False),
            sa.Column("bbox_max_lat", sa.Float(), nullable=False),
            sa.Column("bbox_max_lon", sa.Float(), nullable=False),
            sa.Column("crs", sa.String(length=24), nullable=False, server_default="EPSG:4326"),
            sa.Column("source_name", sa.String(length=160), nullable=False, server_default="osm_odbl_pilot"),
            sa.Column("license", sa.String(length=120), nullable=False, server_default="ODbL-1.0"),
            sa.Column("validation_status", sa.String(length=32), nullable=False, server_default="valid"),
            sa.Column("validation_errors", JSON_DOC, nullable=False, server_default=sa.text("'[]'")),
            sa.Column("valid_from", sa.Date(), nullable=True),
            sa.Column("valid_to", sa.Date(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("published_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("admin_unit_id", "boundary_version", name="uq_admin_boundary_unit_version"),
            sa.CheckConstraint(
                "validation_status IN ('valid', 'quarantined_invalid', 'overlap_warning')",
                name="ck_admin_boundaries_validation_status",
            ),
        )
        op.create_index(
            "ix_administrative_boundaries_admin_unit_id", "administrative_boundaries", ["admin_unit_id"], unique=False
        )
        op.create_index(
            "ix_administrative_boundaries_boundary_version",
            "administrative_boundaries",
            ["boundary_version"],
            unique=False,
        )
        op.create_index(
            "ix_admin_boundaries_version_active",
            "administrative_boundaries",
            ["boundary_version", "is_active"],
            unique=False,
        )
        if is_postgres:
            op.execute(
                "CREATE INDEX IF NOT EXISTS ix_admin_boundaries_geom ON administrative_boundaries USING GIST (geom)"
            )

    if "administrative_unit_mappings" not in existing_tables:
        op.create_table(
            "administrative_unit_mappings",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column(
                "old_unit_id",
                sa.String(length=36),
                sa.ForeignKey("administrative_units.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "new_unit_id",
                sa.String(length=36),
                sa.ForeignKey("administrative_units.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("mapping_version", sa.String(length=64), nullable=False),
            sa.Column("relation_type", sa.String(length=24), nullable=False),
            sa.Column("overlap_ratio", sa.Float(), nullable=False, server_default="1.0"),
            sa.Column("effective_date", sa.Date(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint(
                "old_unit_id", "new_unit_id", "mapping_version", name="uq_admin_unit_mappings_pair_version"
            ),
            sa.CheckConstraint(
                "relation_type IN ('merged_into', 'split_from', 'renamed', 'unchanged')",
                name="ck_admin_unit_mappings_relation",
            ),
        )
        op.create_index(
            "ix_administrative_unit_mappings_old_unit_id", "administrative_unit_mappings", ["old_unit_id"], unique=False
        )
        op.create_index(
            "ix_administrative_unit_mappings_new_unit_id", "administrative_unit_mappings", ["new_unit_id"], unique=False
        )
        op.create_index(
            "ix_administrative_unit_mappings_mapping_version",
            "administrative_unit_mappings",
            ["mapping_version"],
            unique=False,
        )

    if "admin_h3_lookup" not in existing_tables:
        op.create_table(
            "admin_h3_lookup",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("h3_cell", sa.String(length=24), nullable=False),
            sa.Column("resolution", sa.Integer(), nullable=False),
            sa.Column(
                "admin_unit_id",
                sa.String(length=36),
                sa.ForeignKey("administrative_units.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("boundary_version", sa.String(length=64), nullable=False),
            sa.Column("relation_type", sa.String(length=16), nullable=False),
            sa.Column("overlap_ratio", sa.Float(), nullable=False),
            sa.Column("eligible_for_coverage", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("exclusion_reason", sa.String(length=120), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint(
                "h3_cell", "resolution", "admin_unit_id", "boundary_version", name="uq_admin_h3_lookup_cell_unit_ver"
            ),
            sa.CheckConstraint("relation_type IN ('core', 'border')", name="ck_admin_h3_lookup_relation"),
            sa.CheckConstraint("resolution BETWEEN 7 AND 11", name="ck_admin_h3_lookup_resolution"),
            sa.CheckConstraint("overlap_ratio > 0 AND overlap_ratio <= 1.0001", name="ck_admin_h3_lookup_overlap"),
        )
        op.create_index(
            "ix_admin_h3_lookup_unit_ver_res",
            "admin_h3_lookup",
            ["boundary_version", "admin_unit_id", "resolution", "relation_type"],
            unique=False,
        )
        op.create_index(
            "ix_admin_h3_lookup_cell_ver",
            "admin_h3_lookup",
            ["h3_cell", "boundary_version"],
            unique=False,
        )

    existing_poi_cols = {col["name"] for col in inspector.get_columns("pois")}
    new_poi_cols = [
        ("aliases", sa.Column("aliases", JSON_DOC, nullable=False, server_default=sa.text("'[]'"))),
        ("admin_unit_id", sa.Column("admin_unit_id", sa.String(length=36), nullable=True)),
        ("ward_code", sa.Column("ward_code", sa.String(length=32), nullable=True)),
        ("h3_r8", sa.Column("h3_r8", sa.String(length=15), nullable=True)),
        ("boundary_version", sa.Column("boundary_version", sa.String(length=64), nullable=True)),
        (
            "boundary_ambiguous",
            sa.Column("boundary_ambiguous", sa.Boolean(), nullable=False, server_default=sa.false()),
        ),
        ("structured_hours", sa.Column("structured_hours", JSON_DOC, nullable=False, server_default=sa.text("'{}'"))),
        ("catalog_status", sa.Column("catalog_status", sa.String(length=24), nullable=False, server_default="published")),
        ("published_version", sa.Column("published_version", sa.Integer(), nullable=False, server_default="1")),
        ("quality_score", sa.Column("quality_score", sa.Float(), nullable=True)),
        ("quality_version", sa.Column("quality_version", sa.String(length=32), nullable=True)),
        (
            "quality_breakdown",
            sa.Column("quality_breakdown", JSON_DOC, nullable=False, server_default=sa.text("'{}'")),
        ),
    ]
    missing_poi_cols = [(name, col) for name, col in new_poi_cols if name not in existing_poi_cols]
    if missing_poi_cols:
        with op.batch_alter_table("pois") as batch:
            for _name, col in missing_poi_cols:
                batch.add_column(col)
            if "admin_unit_id" not in existing_poi_cols:
                batch.create_foreign_key(
                    "fk_pois_admin_unit_id_administrative_units",
                    "administrative_units",
                    ["admin_unit_id"],
                    ["id"],
                    ondelete="SET NULL",
                )
        op.create_index("ix_pois_admin_unit_id", "pois", ["admin_unit_id"], unique=False)
        op.create_index("ix_pois_ward_code", "pois", ["ward_code"], unique=False)
        op.create_index("ix_pois_h3_r8", "pois", ["h3_r8"], unique=False)
        op.create_index("ix_pois_boundary_version", "pois", ["boundary_version"], unique=False)
        op.create_index("ix_pois_catalog_status", "pois", ["catalog_status"], unique=False)
        op.create_index(
            "ix_pois_h3_r9_status", "pois", ["h3_r9", "catalog_status", "verification_status"], unique=False
        )

    existing_ent_cols = {col["name"] for col in inspector.get_columns("poi_entrances")}
    new_ent_cols = [
        ("allowed_modes", sa.Column("allowed_modes", JSON_DOC, nullable=False, server_default=sa.text("'[]'"))),
        ("opening_hours", sa.Column("opening_hours", JSON_DOC, nullable=False, server_default=sa.text("'{}'"))),
        ("priority", sa.Column("priority", sa.Integer(), nullable=False, server_default="1")),
        (
            "wheelchair_accessible",
            sa.Column("wheelchair_accessible", sa.Boolean(), nullable=False, server_default=sa.false()),
        ),
        ("deleted_at", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True)),
    ]
    missing_ent_cols = [(name, col) for name, col in new_ent_cols if name not in existing_ent_cols]
    if missing_ent_cols:
        with op.batch_alter_table("poi_entrances") as batch:
            for _name, col in missing_ent_cols:
                batch.add_column(col)

    if "poi_footprint_links" not in existing_tables:
        op.create_table(
            "poi_footprint_links",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), nullable=False),
            sa.Column(
                "footprint_id",
                sa.String(length=36),
                sa.ForeignKey("poi_footprints.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("relation_role", sa.String(length=32), nullable=False, server_default="tenant"),
            sa.Column("floor_label", sa.String(length=40), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("poi_id", "footprint_id", name="uq_poi_footprint_links_pair"),
        )
        op.create_index("ix_poi_footprint_links_poi_id", "poi_footprint_links", ["poi_id"], unique=False)
        op.create_index("ix_poi_footprint_links_footprint_id", "poi_footprint_links", ["footprint_id"], unique=False)

    if "poi_aliases" not in existing_tables:
        op.create_table(
            "poi_aliases",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), nullable=False),
            sa.Column("alias_type", sa.String(length=32), nullable=False),
            sa.Column("alias_value", sa.String(length=255), nullable=False),
            sa.Column("source_name", sa.String(length=120), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("alias_type", "alias_value", name="uq_poi_aliases_type_value"),
            sa.CheckConstraint(
                "alias_type IN ('name_alias', 'legacy_id', 'trip_place_id', 'merged_redirect', 'source_id')",
                name="ck_poi_aliases_type",
            ),
        )
        op.create_index("ix_poi_aliases_poi_id", "poi_aliases", ["poi_id"], unique=False)
        op.create_index("ix_poi_aliases_alias_type", "poi_aliases", ["alias_type"], unique=False)
        op.create_index("ix_poi_aliases_alias_value", "poi_aliases", ["alias_value"], unique=False)

    if "poi_versions" not in existing_tables:
        op.create_table(
            "poi_versions",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), nullable=False),
            sa.Column("version_number", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False),
            sa.Column("snapshot", JSON_DOC, nullable=False, server_default=sa.text("'{}'")),
            sa.Column("diff_from_prev", JSON_DOC, nullable=False, server_default=sa.text("'{}'")),
            sa.Column("reason", sa.Text(), nullable=False, server_default=""),
            sa.Column("catalog_version", sa.String(length=64), nullable=False, server_default="v1"),
            sa.Column("created_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column(
                "approved_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
            ),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("poi_id", "version_number", name="uq_poi_versions_poi_ver"),
            sa.CheckConstraint(
                "status IN ('draft', 'pending_review', 'published', 'archived', 'rolled_back', 'rejected')",
                name="ck_poi_versions_status",
            ),
        )
        op.create_index("ix_poi_versions_poi_status", "poi_versions", ["poi_id", "status"], unique=False)

    if "catalog_outbox_events" not in existing_tables:
        op.create_table(
            "catalog_outbox_events",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("event_type", sa.String(length=40), nullable=False),
            sa.Column("aggregate_type", sa.String(length=32), nullable=False, server_default="poi"),
            sa.Column("aggregate_id", sa.String(length=64), nullable=False),
            sa.Column("catalog_version", sa.String(length=64), nullable=False),
            sa.Column("boundary_version", sa.String(length=64), nullable=True),
            sa.Column("old_h3_r9", sa.String(length=24), nullable=True),
            sa.Column("new_h3_r9", sa.String(length=24), nullable=True),
            sa.Column("payload", JSON_DOC, nullable=False, server_default=sa.text("'{}'")),
            sa.Column("idempotency_key", sa.String(length=140), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_error", sa.String(length=1000), nullable=True),
            sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("idempotency_key", name="uq_catalog_outbox_idempotency"),
            sa.CheckConstraint(
                "event_type IN ('PoiPublished', 'EntranceChanged', 'SlotChanged', 'BoundaryVersionUpdated', 'PoiMerged')",
                name="ck_catalog_outbox_event_type",
            ),
            sa.CheckConstraint("status IN ('pending', 'processed', 'failed')", name="ck_catalog_outbox_status"),
        )
        op.create_index("ix_catalog_outbox_events_aggregate_id", "catalog_outbox_events", ["aggregate_id"], unique=False)
        op.create_index(
            "ix_catalog_outbox_status_created", "catalog_outbox_events", ["status", "created_at"], unique=False
        )

    if "duplicate_candidates" not in existing_tables:
        op.create_table(
            "duplicate_candidates",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("poi_a_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), nullable=False),
            sa.Column("poi_b_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), nullable=False),
            sa.Column("score", sa.Float(), nullable=False),
            sa.Column("score_breakdown", JSON_DOC, nullable=False, server_default=sa.text("'{}'")),
            sa.Column("distance_m", sa.Float(), nullable=False),
            sa.Column("cross_border", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("classification", sa.String(length=32), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
            sa.Column(
                "canonical_poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="SET NULL"), nullable=True
            ),
            sa.Column(
                "reviewed_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
            ),
            sa.Column("review_note", sa.Text(), nullable=False, server_default=""),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("poi_a_id", "poi_b_id", name="uq_duplicate_candidates_pair"),
            sa.CheckConstraint("poi_a_id < poi_b_id", name="ck_duplicate_candidates_canonical_order"),
            sa.CheckConstraint(
                "classification IN ('likely_duplicate', 'same_building_distinct', 'distinct_branch', 'uncertain')",
                name="ck_duplicate_candidates_classification",
            ),
            sa.CheckConstraint(
                "status IN ('pending', 'merged', 'kept_separate', 'split')",
                name="ck_duplicate_candidates_status",
            ),
        )
        op.create_index("ix_duplicate_candidates_poi_a_id", "duplicate_candidates", ["poi_a_id"], unique=False)
        op.create_index("ix_duplicate_candidates_poi_b_id", "duplicate_candidates", ["poi_b_id"], unique=False)
        op.create_index("ix_duplicate_candidates_status", "duplicate_candidates", ["status"], unique=False)

    if "mapops_tasks" not in existing_tables:
        op.create_table(
            "mapops_tasks",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("scope_type", sa.String(length=32), nullable=False),
            sa.Column("scope_key", sa.String(length=160), nullable=False),
            sa.Column("h3_cells", JSON_DOC, nullable=False, server_default=sa.text("'[]'")),
            sa.Column(
                "admin_unit_id",
                sa.String(length=36),
                sa.ForeignKey("administrative_units.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="SET NULL"), nullable=True),
            sa.Column("boundary_version", sa.String(length=64), nullable=False, server_default="hcmc-pilot-2026.1"),
            sa.Column("border_rule", sa.String(length=40), nullable=False, server_default="dominant_overlap"),
            sa.Column("missing_fields_focus", JSON_DOC, nullable=False, server_default=sa.text("'[]'")),
            sa.Column(
                "assignee_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
            ),
            sa.Column(
                "reviewer_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
            ),
            sa.Column("priority", sa.Float(), nullable=False, server_default="50.0"),
            sa.Column("priority_breakdown", JSON_DOC, nullable=False, server_default=sa.text("'{}'")),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="open"),
            sa.Column("deadline", sa.DateTime(timezone=True), nullable=True),
            sa.Column("audit_trail", JSON_DOC, nullable=False, server_default=sa.text("'[]'")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "scope_type IN ('h3_cluster', 'cell_unit_intersection', 'poi_record')",
                name="ck_mapops_tasks_scope_type",
            ),
            sa.CheckConstraint(
                "status IN ('open', 'in_progress', 'in_review', 'completed', 'cancelled')",
                name="ck_mapops_tasks_status",
            ),
        )
        op.create_index("ix_mapops_tasks_admin_unit_id", "mapops_tasks", ["admin_unit_id"], unique=False)
        op.create_index("ix_mapops_tasks_poi_id", "mapops_tasks", ["poi_id"], unique=False)
        op.create_index("ix_mapops_tasks_assignee_id", "mapops_tasks", ["assignee_id"], unique=False)
        op.create_index("ix_mapops_tasks_status_priority", "mapops_tasks", ["status", "priority"], unique=False)
        op.create_index("ix_mapops_tasks_scope_key_status", "mapops_tasks", ["scope_key", "status"], unique=False)

    if "mapops_kpi_snapshots" not in existing_tables:
        op.create_table(
            "mapops_kpi_snapshots",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("period_key", sa.String(length=40), nullable=False),
            sa.Column("actor_id", sa.String(length=64), nullable=False),
            sa.Column(
                "admin_unit_id",
                sa.String(length=36),
                sa.ForeignKey("administrative_units.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("boundary_version", sa.String(length=64), nullable=False),
            sa.Column("catalog_version", sa.String(length=64), nullable=False),
            sa.Column("approved_pois_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("avg_quality_score", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("new_covered_cells_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("kpi_score", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("formula_config", JSON_DOC, nullable=False, server_default=sa.text("'{}'")),
            sa.Column("explanation", JSON_DOC, nullable=False, server_default=sa.text("'{}'")),
            sa.Column("locked", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("period_key", "actor_id", "boundary_version", name="uq_mapops_kpi_period_actor_ver"),
        )
        op.create_index("ix_mapops_kpi_snapshots_period_key", "mapops_kpi_snapshots", ["period_key"], unique=False)
        op.create_index("ix_mapops_kpi_snapshots_actor_id", "mapops_kpi_snapshots", ["actor_id"], unique=False)


def downgrade() -> None:
    for table_name in (
        "mapops_kpi_snapshots",
        "mapops_tasks",
        "duplicate_candidates",
        "catalog_outbox_events",
        "poi_versions",
        "poi_aliases",
        "poi_footprint_links",
    ):
        op.drop_table(table_name)

    with op.batch_alter_table("poi_entrances") as batch:
        for col in ("deleted_at", "wheelchair_accessible", "priority", "opening_hours", "allowed_modes"):
            batch.drop_column(col)

    for idx_name in (
        "ix_pois_h3_r9_status",
        "ix_pois_catalog_status",
        "ix_pois_boundary_version",
        "ix_pois_h3_r8",
        "ix_pois_ward_code",
        "ix_pois_admin_unit_id",
    ):
        op.drop_index(idx_name, table_name="pois")

    with op.batch_alter_table("pois") as batch:
        batch.drop_constraint("fk_pois_admin_unit_id_administrative_units", type_="foreignkey")
        for col in (
            "quality_breakdown",
            "quality_version",
            "quality_score",
            "published_version",
            "catalog_status",
            "structured_hours",
            "boundary_ambiguous",
            "boundary_version",
            "h3_r8",
            "ward_code",
            "admin_unit_id",
            "aliases",
        ):
            batch.drop_column(col)

    for table_name in (
        "admin_h3_lookup",
        "administrative_unit_mappings",
        "administrative_boundaries",
        "administrative_units",
    ):
        op.drop_table(table_name)

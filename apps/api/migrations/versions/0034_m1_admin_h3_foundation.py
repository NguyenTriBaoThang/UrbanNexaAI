"""M1 administrative units, versioned boundary polygons, validation queue, merge history, and POI snapshots.

Revision ID: 0034_m1_admin_h3_foundation
Revises: 0033_m1_source_evidence
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from app.db.spatial import MultiPolygonGeometry

revision = "0034_m1_admin_h3_foundation"
down_revision = "0033_m1_source_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    document = sa.JSON().with_variant(JSONB(), "postgresql")

    op.create_table(
        "m1_administrative_units",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("normalized_name", sa.String(length=180), nullable=False),
        sa.Column("level", sa.String(length=24), nullable=False),
        sa.Column(
            "parent_id",
            sa.String(length=36),
            sa.ForeignKey("m1_administrative_units.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("is_historical", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="active"),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_name", sa.String(length=180), nullable=False, server_default=""),
        sa.Column("source_uri", sa.String(length=1000), nullable=True),
        sa.Column("metadata_json", document, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", "version", name="uq_m1_admin_units_code_version"),
        sa.CheckConstraint("level IN ('province', 'district', 'ward')", name="ck_m1_admin_units_level"),
        sa.CheckConstraint("status IN ('active', 'historical', 'draft', 'archived')", name="ck_m1_admin_units_status"),
    )
    op.create_index("ix_m1_administrative_units_code", "m1_administrative_units", ["code"], unique=False)
    op.create_index("ix_m1_administrative_units_name", "m1_administrative_units", ["name"], unique=False)
    op.create_index(
        "ix_m1_administrative_units_normalized_name", "m1_administrative_units", ["normalized_name"], unique=False
    )
    op.create_index("ix_m1_administrative_units_level", "m1_administrative_units", ["level"], unique=False)
    op.create_index("ix_m1_administrative_units_parent_id", "m1_administrative_units", ["parent_id"], unique=False)
    op.create_index("ix_m1_administrative_units_version", "m1_administrative_units", ["version"], unique=False)

    op.create_table(
        "boundary_manifests",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("source_name", sa.String(length=180), nullable=False),
        sa.Column("source_uri", sa.String(length=1000), nullable=True),
        sa.Column("license", sa.String(length=120), nullable=True),
        sa.Column("crs", sa.String(length=32), nullable=False, server_default="EPSG:4326"),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="draft"),
        sa.Column("summary", document, nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'validated', 'published', 'archived', 'rolled_back')",
            name="ck_boundary_manifests_status",
        ),
    )
    op.create_index("ix_boundary_manifests_version", "boundary_manifests", ["version"], unique=True)

    op.create_table(
        "m1_administrative_boundaries",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "unit_id",
            sa.String(length=36),
            sa.ForeignKey("m1_administrative_units.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "manifest_id",
            sa.String(length=36),
            sa.ForeignKey("boundary_manifests.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("crs", sa.String(length=32), nullable=False, server_default="EPSG:4326"),
        sa.Column("srid", sa.Integer(), nullable=False, server_default="4326"),
        sa.Column("geom", MultiPolygonGeometry(), nullable=True),
        sa.Column("raw_geojson", document, nullable=False),
        sa.Column("bbox", document, nullable=False),
        sa.Column("area_sqkm", sa.Float(), nullable=True),
        sa.Column("is_valid_geom", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("validation_status", sa.String(length=24), nullable=False, server_default="valid"),
        sa.Column("source_name", sa.String(length=180), nullable=False, server_default=""),
        sa.Column("source_uri", sa.String(length=1000), nullable=True),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("unit_id", "version", name="uq_m1_admin_boundaries_unit_version"),
        sa.CheckConstraint(
            "validation_status IN ('valid', 'invalid', 'pending_review')",
            name="ck_m1_admin_boundaries_val_status",
        ),
    )
    op.create_index("ix_m1_administrative_boundaries_unit_id", "m1_administrative_boundaries", ["unit_id"], unique=False)
    op.create_index(
        "ix_m1_administrative_boundaries_manifest_id", "m1_administrative_boundaries", ["manifest_id"], unique=False
    )
    op.create_index("ix_m1_administrative_boundaries_version", "m1_administrative_boundaries", ["version"], unique=False)
    if is_postgres:
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_m1_administrative_boundaries_geom ON m1_administrative_boundaries USING GIST (geom)"
        )

    op.create_table(
        "boundary_validation_issues",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column(
            "manifest_id",
            sa.String(length=36),
            sa.ForeignKey("boundary_manifests.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "boundary_id",
            sa.String(length=36),
            sa.ForeignKey("m1_administrative_boundaries.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "unit_id",
            sa.String(length=36),
            sa.ForeignKey("m1_administrative_units.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "related_unit_id",
            sa.String(length=36),
            sa.ForeignKey("m1_administrative_units.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("issue_type", sa.String(length=32), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="error"),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("details", document, nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="open"),
        sa.Column("resolved_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "issue_type IN ('invalid_geometry', 'self_intersection', 'overlap', 'gap', 'crs_mismatch', 'empty_geometry')",
            name="ck_boundary_validation_issue_type",
        ),
        sa.CheckConstraint("severity IN ('error', 'warning')", name="ck_boundary_validation_severity"),
        sa.CheckConstraint("status IN ('open', 'resolved', 'ignored')", name="ck_boundary_validation_status"),
    )
    op.create_index("ix_boundary_validation_issues_version", "boundary_validation_issues", ["version"], unique=False)
    op.create_index("ix_boundary_validation_issues_manifest_id", "boundary_validation_issues", ["manifest_id"], unique=False)
    op.create_index("ix_boundary_validation_issues_boundary_id", "boundary_validation_issues", ["boundary_id"], unique=False)
    op.create_index("ix_boundary_validation_issues_issue_type", "boundary_validation_issues", ["issue_type"], unique=False)
    op.create_index("ix_boundary_validation_issues_status", "boundary_validation_issues", ["status"], unique=False)

    op.create_table(
        "administrative_unit_history",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "old_unit_id",
            sa.String(length=36),
            sa.ForeignKey("m1_administrative_units.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "new_unit_id",
            sa.String(length=36),
            sa.ForeignKey("m1_administrative_units.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("transition_type", sa.String(length=24), nullable=False),
        sa.Column("old_version", sa.String(length=64), nullable=False),
        sa.Column("new_version", sa.String(length=64), nullable=False),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("share_ratio", sa.Float(), nullable=True),
        sa.Column("legal_ref", sa.String(length=255), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("old_unit_id", "new_unit_id", "old_version", "new_version", name="uq_admin_unit_history_edge"),
        sa.CheckConstraint(
            "transition_type IN ('merge', 'split', 'rename', 'boundary_adjust', 'abolish')",
            name="ck_admin_unit_history_type",
        ),
    )
    op.create_index("ix_administrative_unit_history_old_unit_id", "administrative_unit_history", ["old_unit_id"], unique=False)
    op.create_index("ix_administrative_unit_history_new_unit_id", "administrative_unit_history", ["new_unit_id"], unique=False)
    op.create_index("ix_administrative_unit_history_old_version", "administrative_unit_history", ["old_version"], unique=False)
    op.create_index("ix_administrative_unit_history_new_version", "administrative_unit_history", ["new_version"], unique=False)

    op.create_table(
        "poi_admin_snapshots",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), nullable=False),
        sa.Column("boundary_version", sa.String(length=64), nullable=False),
        sa.Column(
            "admin_unit_id",
            sa.String(length=36),
            sa.ForeignKey("m1_administrative_units.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("admin_unit_code", sa.String(length=32), nullable=True),
        sa.Column("admin_unit_name", sa.String(length=180), nullable=True),
        sa.Column("parent_unit_name", sa.String(length=180), nullable=True),
        sa.Column("address_snapshot", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("assignment_status", sa.String(length=24), nullable=False, server_default="unassigned"),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("poi_id", "boundary_version", name="uq_poi_admin_snapshot_version"),
        sa.CheckConstraint(
            "assignment_status IN ('assigned', 'ambiguous', 'outside', 'unassigned')",
            name="ck_poi_admin_snapshot_status",
        ),
    )
    op.create_index("ix_poi_admin_snapshots_poi_id", "poi_admin_snapshots", ["poi_id"], unique=False)
    op.create_index("ix_poi_admin_snapshots_boundary_version", "poi_admin_snapshots", ["boundary_version"], unique=False)
    op.create_index("ix_poi_admin_snapshots_admin_unit_id", "poi_admin_snapshots", ["admin_unit_id"], unique=False)
    op.create_index("ix_poi_admin_snapshots_is_current", "poi_admin_snapshots", ["is_current"], unique=False)

    with op.batch_alter_table("pois") as batch:
        batch.add_column(sa.Column("m1_admin_unit_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("m1_boundary_version", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("admin_assignment_status", sa.String(length=24), nullable=False, server_default="unassigned"))
        batch.create_foreign_key(
            "fk_pois_m1_admin_unit_id",
            "m1_administrative_units",
            ["m1_admin_unit_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_index("ix_pois_m1_admin_unit_id", "pois", ["m1_admin_unit_id"], unique=False)
    op.create_index("ix_pois_m1_boundary_version", "pois", ["m1_boundary_version"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_pois_m1_boundary_version", table_name="pois")
    op.drop_index("ix_pois_m1_admin_unit_id", table_name="pois")
    with op.batch_alter_table("pois") as batch:
        batch.drop_constraint("fk_pois_m1_admin_unit_id", type_="foreignkey")
        batch.drop_column("admin_assignment_status")
        batch.drop_column("m1_boundary_version")
        batch.drop_column("m1_admin_unit_id")

    op.drop_table("poi_admin_snapshots")
    op.drop_table("administrative_unit_history")
    op.drop_table("boundary_validation_issues")
    op.drop_table("m1_administrative_boundaries")
    op.drop_table("boundary_manifests")
    op.drop_table("m1_administrative_units")

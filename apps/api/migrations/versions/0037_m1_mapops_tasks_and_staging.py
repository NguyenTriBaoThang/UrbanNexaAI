"""M1 MapOps work packages, exclusive spatial scope locks, and package staging rows.

Revision ID: 0037_m1_mapops_tasks_and_staging
Revises: 0036_m1_duplicates_and_indexes
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0037_m1_mapops_tasks_and_staging"
down_revision = "0036_m1_duplicates_and_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    document = sa.JSON().with_variant(JSONB(), "postgresql")

    op.create_table(
        "map_work_packages",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("boundary_version", sa.String(length=64), nullable=False),
        sa.Column("scope_type", sa.String(length=32), nullable=False),
        sa.Column(
            "unit_id",
            sa.String(length=36),
            sa.ForeignKey("m1_administrative_units.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("cell_ids", document, nullable=False),
        sa.Column("owner_team", sa.String(length=120), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewer_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="open"),
        sa.Column("dispute_note", sa.Text(), nullable=True),
        sa.Column("reassignment_reason", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "scope_type IN ('cell_cluster', 'cell_unit_intersection')",
            name="ck_map_pkg_scope_type",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'in_progress', 'in_review', 'disputed', 'completed', 'cancelled')",
            name="ck_map_pkg_status",
        ),
    )
    op.create_index("ix_map_work_packages_boundary_version", "map_work_packages", ["boundary_version"], unique=False)
    op.create_index("ix_map_work_packages_unit_id", "map_work_packages", ["unit_id"], unique=False)
    op.create_index("ix_map_work_packages_owner_team", "map_work_packages", ["owner_team"], unique=False)
    op.create_index("ix_map_work_packages_status", "map_work_packages", ["status"], unique=False)

    op.create_table(
        "map_work_package_locks",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "package_id",
            sa.String(length=36),
            sa.ForeignKey("map_work_packages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("boundary_version", sa.String(length=64), nullable=False),
        sa.Column("cell", sa.String(length=15), nullable=False),
        sa.Column("unit_scope", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("boundary_version", "cell", "unit_scope", name="uq_map_pkg_lock_scope"),
    )
    op.create_index("ix_map_work_package_locks_package_id", "map_work_package_locks", ["package_id"], unique=False)
    op.create_index(
        "ix_map_work_package_locks_boundary_version", "map_work_package_locks", ["boundary_version"], unique=False
    )
    op.create_index("ix_map_work_package_locks_cell", "map_work_package_locks", ["cell"], unique=False)
    op.create_index(
        "ix_map_pkg_lock_ver_cell", "map_work_package_locks", ["boundary_version", "cell"], unique=False
    )

    op.create_table(
        "map_work_package_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "package_id",
            sa.String(length=36),
            sa.ForeignKey("map_work_packages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("actor_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("from_owner", sa.String(length=120), nullable=True),
        sa.Column("to_owner", sa.String(length=120), nullable=True),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("details", document, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('created', 'reassigned', 'dispute_opened', 'dispute_resolved', "
            "'status_changed', 'staging_imported', 'completed', 'cancelled')",
            name="ck_map_pkg_event_type",
        ),
    )
    op.create_index("ix_map_work_package_events_package_id", "map_work_package_events", ["package_id"], unique=False)
    op.create_index("ix_map_work_package_events_event_type", "map_work_package_events", ["event_type"], unique=False)

    op.create_table(
        "map_staging_rows",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "package_id",
            sa.String(length=36),
            sa.ForeignKey("map_work_packages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("import_format", sa.String(length=16), nullable=False),
        sa.Column("source_name", sa.String(length=180), nullable=False),
        sa.Column("batch_sha256", sa.String(length=64), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("external_key", sa.String(length=160), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("raw_payload", document, nullable=False),
        sa.Column("normalized_fields", document, nullable=False),
        sa.Column("h3_r9", sa.String(length=15), nullable=True),
        sa.Column("in_package_scope", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("matched_poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="SET NULL"), nullable=True),
        sa.Column("diff_summary", document, nullable=False),
        sa.Column("validation_errors", document, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending_review"),
        sa.Column("target_poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("package_id", "external_key", name="uq_map_staging_pkg_ext_key"),
        sa.CheckConstraint("import_format IN ('csv', 'geojson', 'json')", name="ck_map_staging_format"),
        sa.CheckConstraint(
            "status IN ('pending_review', 'approved_new', 'approved_update', "
            "'rejected', 'invalid', 'accepted_into_catalog')",
            name="ck_map_staging_status",
        ),
    )
    op.create_index("ix_map_staging_rows_package_id", "map_staging_rows", ["package_id"], unique=False)
    op.create_index("ix_map_staging_rows_batch_sha256", "map_staging_rows", ["batch_sha256"], unique=False)
    op.create_index("ix_map_staging_rows_external_key", "map_staging_rows", ["external_key"], unique=False)
    op.create_index("ix_map_staging_rows_h3_r9", "map_staging_rows", ["h3_r9"], unique=False)
    op.create_index("ix_map_staging_rows_matched_poi_id", "map_staging_rows", ["matched_poi_id"], unique=False)
    op.create_index("ix_map_staging_rows_status", "map_staging_rows", ["status"], unique=False)
    op.create_index("ix_map_staging_rows_target_poi_id", "map_staging_rows", ["target_poi_id"], unique=False)


def downgrade() -> None:
    op.drop_table("map_staging_rows")
    op.drop_table("map_work_package_events")
    op.drop_table("map_work_package_locks")
    op.drop_table("map_work_packages")

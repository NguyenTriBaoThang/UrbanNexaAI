"""M1 m1_admin_h3_lookup, POI assignment review columns, and index_rebuild_jobs.

Revision ID: 0035_m1_h3_lookup_and_rebuild
Revises: 0034_m1_admin_h3_foundation
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from app.db.spatial import MultiPolygonGeometry

revision = "0035_m1_h3_lookup_and_rebuild"
down_revision = "0034_m1_admin_h3_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    document = sa.JSON().with_variant(JSONB(), "postgresql")

    with op.batch_alter_table("poi_admin_snapshots") as batch:
        batch.add_column(sa.Column("assignment_reason", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("candidate_units", document, nullable=False, server_default="[]"))
        batch.add_column(sa.Column("reviewed_by", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("review_note", sa.Text(), nullable=True))
        batch.create_foreign_key(
            "fk_poi_admin_snapshots_reviewed_by_users",
            "users",
            ["reviewed_by"],
            ["id"],
            ondelete="SET NULL",
        )

    op.create_table(
        "m1_admin_h3_lookup",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("cell", sa.String(length=15), nullable=False),
        sa.Column("res", sa.Integer(), nullable=False),
        sa.Column(
            "unit_id",
            sa.String(length=36),
            sa.ForeignKey("m1_administrative_units.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("boundary_version", sa.String(length=64), nullable=False),
        sa.Column("intersection_type", sa.String(length=16), nullable=False),
        sa.Column("overlap_ratio", sa.Float(), nullable=False),
        sa.Column("cell_geom", MultiPolygonGeometry(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("cell", "res", "unit_id", "boundary_version", name="uq_m1_admin_h3_lookup_cell_unit_ver"),
        sa.CheckConstraint("intersection_type IN ('core', 'border')", name="ck_m1_admin_h3_lookup_type"),
        sa.CheckConstraint("overlap_ratio > 0.0 AND overlap_ratio <= 1.000001", name="ck_m1_admin_h3_lookup_overlap_ratio"),
    )
    op.create_index("ix_m1_admin_h3_lookup_cell", "m1_admin_h3_lookup", ["cell"], unique=False)
    op.create_index("ix_m1_admin_h3_lookup_res", "m1_admin_h3_lookup", ["res"], unique=False)
    op.create_index("ix_m1_admin_h3_lookup_unit_id", "m1_admin_h3_lookup", ["unit_id"], unique=False)
    op.create_index("ix_m1_admin_h3_lookup_boundary_version", "m1_admin_h3_lookup", ["boundary_version"], unique=False)
    op.create_index("ix_m1_admin_h3_lookup_intersection_type", "m1_admin_h3_lookup", ["intersection_type"], unique=False)
    op.create_index(
        "ix_m1_admin_h3_lookup_ver_res_cell",
        "m1_admin_h3_lookup",
        ["boundary_version", "res", "cell"],
        unique=False,
    )
    op.create_index(
        "ix_m1_admin_h3_lookup_ver_unit_res",
        "m1_admin_h3_lookup",
        ["boundary_version", "unit_id", "res"],
        unique=False,
    )
    if is_postgres:
        op.execute("CREATE INDEX IF NOT EXISTS ix_m1_admin_h3_lookup_cell_geom ON m1_admin_h3_lookup USING GIST (cell_geom)")

    op.create_table(
        "index_rebuild_jobs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("boundary_version", sa.String(length=64), nullable=False),
        sa.Column("resolutions", document, nullable=False),
        sa.Column("scope", sa.String(length=24), nullable=False, server_default="full"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="completed"),
        sa.Column("lookup_rows_written", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pois_processed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pois_assigned", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pois_ambiguous", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pois_outside", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("triggered_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("details", document, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("scope IN ('full', 'lookup_only', 'poi_only', 'rollback')", name="ck_index_rebuild_scope"),
        sa.CheckConstraint("status IN ('completed', 'failed', 'rolled_back')", name="ck_index_rebuild_status"),
    )
    op.create_index("ix_index_rebuild_jobs_boundary_version", "index_rebuild_jobs", ["boundary_version"], unique=False)


def downgrade() -> None:
    op.drop_table("index_rebuild_jobs")
    op.drop_table("m1_admin_h3_lookup")
    with op.batch_alter_table("poi_admin_snapshots") as batch:
        batch.drop_constraint("fk_poi_admin_snapshots_reviewed_by_users", type_="foreignkey")
        batch.drop_column("review_note")
        batch.drop_column("reviewed_at")
        batch.drop_column("reviewed_by")
        batch.drop_column("candidate_units")
        batch.drop_column("assignment_reason")

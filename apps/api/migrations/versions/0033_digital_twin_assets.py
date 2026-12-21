"""3D Digital Twin asset registry and transform calibration version history.

Revision ID: 0033_digital_twin_assets
Revises: 0032_geo_catalog_boundaries
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0033_digital_twin_assets"
down_revision = "0032_geo_catalog_boundaries"
branch_labels = None
depends_on = None

JSON_DOC = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    bind = op.get_bind()
    existing_tables = set(sa.inspect(bind).get_table_names())

    if "landmark_assets" not in existing_tables:
        op.create_table(
            "landmark_assets",
            sa.Column("glb_id", sa.String(length=64), primary_key=True),
            sa.Column("display_name", sa.String(length=180), nullable=False),
            sa.Column("poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="SET NULL"), nullable=True),
            sa.Column(
                "footprint_id",
                sa.String(length=36),
                sa.ForeignKey("poi_footprints.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("uri", sa.String(length=500), nullable=False),
            sa.Column("anchor_lat", sa.Float(), nullable=False),
            sa.Column("anchor_lon", sa.Float(), nullable=False),
            sa.Column("altitude_m", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("heading_deg", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("pitch_deg", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("roll_deg", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("scale_m", sa.Float(), nullable=False, server_default="25.0"),
            sa.Column("lod_min_zoom", sa.Float(), nullable=False, server_default="14.8"),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("file_size_bytes", sa.BigInteger(), nullable=True),
            sa.Column("glb_valid", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("validation_summary", JSON_DOC, nullable=False, server_default=sa.text("'{}'")),
            sa.Column(
                "license",
                sa.String(length=120),
                nullable=False,
                server_default="CC-BY-4.0 / Project Asset",
            ),
            sa.Column("source_name", sa.String(length=160), nullable=False, server_default="urbannexa_3d_studio"),
            sa.Column("source_url", sa.String(length=500), nullable=True),
            sa.Column("review_status", sa.String(length=24), nullable=False, server_default="draft"),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column(
                "updated_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
            ),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "review_status IN ('approved', 'draft', 'missing', 'invalid', 'archived')",
                name="ck_landmark_assets_review_status",
            ),
            sa.CheckConstraint("scale_m > 0 AND scale_m <= 2000", name="ck_landmark_assets_scale_bounds"),
            sa.CheckConstraint("heading_deg >= 0 AND heading_deg < 360", name="ck_landmark_assets_heading_bounds"),
        )
        op.create_index("ix_landmark_assets_poi_id", "landmark_assets", ["poi_id"], unique=False)
        op.create_index("ix_landmark_assets_footprint_id", "landmark_assets", ["footprint_id"], unique=False)
        op.create_index("ix_landmark_assets_review_status", "landmark_assets", ["review_status"], unique=False)
        op.create_index(
            "ix_landmark_assets_status_coords",
            "landmark_assets",
            ["review_status", "anchor_lat", "anchor_lon"],
            unique=False,
        )

    if "landmark_transform_versions" not in existing_tables:
        op.create_table(
            "landmark_transform_versions",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column(
                "glb_id",
                sa.String(length=64),
                sa.ForeignKey("landmark_assets.glb_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("version_number", sa.Integer(), nullable=False),
            sa.Column("anchor_lat", sa.Float(), nullable=False),
            sa.Column("anchor_lon", sa.Float(), nullable=False),
            sa.Column("altitude_m", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("heading_deg", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("pitch_deg", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("roll_deg", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("scale_m", sa.Float(), nullable=False),
            sa.Column("reason", sa.Text(), nullable=False, server_default=""),
            sa.Column(
                "created_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
            ),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("glb_id", "version_number", name="uq_landmark_transform_glb_ver"),
        )
        op.create_index(
            "ix_landmark_transform_versions_glb_id", "landmark_transform_versions", ["glb_id"], unique=False
        )
        op.create_index(
            "ix_landmark_transform_glb_created",
            "landmark_transform_versions",
            ["glb_id", "created_at"],
            unique=False,
        )


def downgrade() -> None:
    op.drop_table("landmark_transform_versions")
    op.drop_table("landmark_assets")

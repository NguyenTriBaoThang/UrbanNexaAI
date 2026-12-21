"""M1 cross-border duplicate queue, POI redirects, and composite H3/boundary indexes.

Revision ID: 0036_m1_duplicates_and_indexes
Revises: 0035_m1_h3_lookup_and_rebuild
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0036_m1_duplicates_and_indexes"
down_revision = "0035_m1_h3_lookup_and_rebuild"
branch_labels = None
depends_on = None


def upgrade() -> None:
    document = sa.JSON().with_variant(JSONB(), "postgresql")

    op.create_index("ix_pois_m1_h3_r9_ver_status", "pois", ["h3_r9", "verification_status"], unique=False)
    op.create_index(
        "ix_pois_m1_boundary_unit_status",
        "pois",
        ["m1_boundary_version", "m1_admin_unit_id", "verification_status"],
        unique=False,
    )

    op.create_table(
        "poi_duplicate_candidates",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("poi_a_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), nullable=False),
        sa.Column("poi_b_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), nullable=False),
        sa.Column("distance_m", sa.Float(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("classification", sa.String(length=32), nullable=False, server_default="needs_review"),
        sa.Column("reasons", document, nullable=False),
        sa.Column("score_breakdown", document, nullable=False),
        sa.Column("threshold_version", sa.String(length=32), nullable=False, server_default="dedup-v1"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="open"),
        sa.Column("reviewed_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("poi_a_id", "poi_b_id", name="uq_poi_dup_pair"),
        sa.CheckConstraint("poi_a_id < poi_b_id", name="ck_poi_dup_canonical_order"),
        sa.CheckConstraint(
            "classification IN ('likely_duplicate', 'needs_review', 'same_building', 'different_branch', 'distinct')",
            name="ck_poi_dup_classification",
        ),
        sa.CheckConstraint("status IN ('open', 'merged', 'split_distinct', 'dismissed')", name="ck_poi_dup_status"),
    )
    op.create_index("ix_poi_duplicate_candidates_poi_a_id", "poi_duplicate_candidates", ["poi_a_id"], unique=False)
    op.create_index("ix_poi_duplicate_candidates_poi_b_id", "poi_duplicate_candidates", ["poi_b_id"], unique=False)
    op.create_index("ix_poi_duplicate_candidates_score", "poi_duplicate_candidates", ["score"], unique=False)
    op.create_index("ix_poi_duplicate_candidates_status", "poi_duplicate_candidates", ["status"], unique=False)
    op.create_index("ix_poi_dup_status_score", "poi_duplicate_candidates", ["status", "score"], unique=False)

    op.create_table(
        "poi_redirects",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("source_poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "duplicate_candidate_id",
            sa.String(length=36),
            sa.ForeignKey("poi_duplicate_candidates.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("merged_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("relinked_counts", document, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_poi_redirects_source_poi_id", "poi_redirects", ["source_poi_id"], unique=True)
    op.create_index("ix_poi_redirects_target_poi_id", "poi_redirects", ["target_poi_id"], unique=False)


def downgrade() -> None:
    op.drop_table("poi_redirects")
    op.drop_table("poi_duplicate_candidates")
    op.drop_index("ix_pois_m1_boundary_unit_status", table_name="pois")
    op.drop_index("ix_pois_m1_h3_r9_ver_status", table_name="pois")

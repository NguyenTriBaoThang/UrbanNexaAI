"""M1 POI quality snapshots, H3 R9 denominator eligibility, KPI periods & reward dedup ledger.

Revision ID: 0038_m1_quality_coverage_kpi
Revises: 0037_m1_mapops_tasks_and_staging
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0038_m1_quality_coverage_kpi"
down_revision = "0037_m1_mapops_tasks_and_staging"
branch_labels = None
depends_on = None


def upgrade() -> None:
    document = sa.JSON().with_variant(JSONB(), "postgresql")

    op.create_table(
        "poi_quality_snapshots",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("poi_id", sa.String(length=36), sa.ForeignKey("pois.id", ondelete="CASCADE"), nullable=False),
        sa.Column("formula_version", sa.String(length=32), nullable=False, server_default="poi-q-v1"),
        sa.Column("boundary_version", sa.String(length=64), nullable=False, server_default="none"),
        sa.Column("total_score", sa.Float(), nullable=False),
        sa.Column("normalized_score", sa.Float(), nullable=False),
        sa.Column("eligible_for_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("counted_as_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("components", document, nullable=False),
        sa.Column("missing_requirements", document, nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("poi_id", "formula_version", "boundary_version", name="uq_poi_quality_ver"),
    )
    op.create_index("ix_poi_quality_snapshots_poi_id", "poi_quality_snapshots", ["poi_id"], unique=False)
    op.create_index(
        "ix_poi_quality_snapshots_boundary_version", "poi_quality_snapshots", ["boundary_version"], unique=False
    )

    op.create_table(
        "h3_cell_eligibility_overrides",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("boundary_version", sa.String(length=64), nullable=False),
        sa.Column("cell", sa.String(length=15), nullable=False),
        sa.Column("unit_scope", sa.String(length=36), nullable=False, server_default="*"),
        sa.Column("is_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("exclusion_reason", sa.String(length=64), nullable=False),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("boundary_version", "cell", "unit_scope", name="uq_h3_elig_ver_cell_unit"),
    )
    op.create_index(
        "ix_h3_cell_eligibility_overrides_boundary_version",
        "h3_cell_eligibility_overrides",
        ["boundary_version"],
        unique=False,
    )
    op.create_index("ix_h3_cell_eligibility_overrides_cell", "h3_cell_eligibility_overrides", ["cell"], unique=False)

    op.create_table(
        "kpi_periods",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("period_key", sa.String(length=64), nullable=False),
        sa.Column("boundary_version", sa.String(length=64), nullable=False),
        sa.Column("formula_version", sa.String(length=32), nullable=False, server_default="kpi-v1"),
        sa.Column("new_cell_weight", sa.Float(), nullable=False, server_default="2.0"),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="draft"),
        sa.Column("closed_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("summary", document, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("period_key", "boundary_version", name="uq_kpi_period_key_ver"),
        sa.CheckConstraint("status IN ('draft', 'closed')", name="ck_kpi_period_status"),
    )
    op.create_index("ix_kpi_periods_period_key", "kpi_periods", ["period_key"], unique=False)
    op.create_index("ix_kpi_periods_boundary_version", "kpi_periods", ["boundary_version"], unique=False)
    op.create_index("ix_kpi_periods_status", "kpi_periods", ["status"], unique=False)

    op.create_table(
        "kpi_leaderboard_entries",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("period_id", sa.String(length=36), sa.ForeignKey("kpi_periods.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_key", sa.String(length=120), nullable=False),
        sa.Column("valid_poi_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("new_covered_cell_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("poi_points", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("cell_points", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("manual_adjustment", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("total_points", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("explanation", document, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("period_id", "actor_key", name="uq_kpi_entry_period_actor"),
    )
    op.create_index("ix_kpi_leaderboard_entries_period_id", "kpi_leaderboard_entries", ["period_id"], unique=False)
    op.create_index("ix_kpi_leaderboard_entries_actor_key", "kpi_leaderboard_entries", ["actor_key"], unique=False)
    op.create_index("ix_kpi_leaderboard_entries_total_points", "kpi_leaderboard_entries", ["total_points"], unique=False)

    op.create_table(
        "kpi_reward_claims",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("claim_type", sa.String(length=16), nullable=False),
        sa.Column("entity_key", sa.String(length=64), nullable=False),
        sa.Column("period_id", sa.String(length=36), sa.ForeignKey("kpi_periods.id", ondelete="CASCADE"), nullable=False),
        sa.Column("boundary_version", sa.String(length=64), nullable=False),
        sa.Column("actor_key", sa.String(length=120), nullable=False),
        sa.Column("points_awarded", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("claim_type", "entity_key", name="uq_kpi_single_reward_claim"),
        sa.CheckConstraint("claim_type IN ('poi', 'h3_r9')", name="ck_kpi_claim_type"),
    )
    op.create_index("ix_kpi_reward_claims_entity_key", "kpi_reward_claims", ["entity_key"], unique=False)
    op.create_index("ix_kpi_reward_claims_period_id", "kpi_reward_claims", ["period_id"], unique=False)

    op.create_table(
        "kpi_adjustment_logs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("period_id", sa.String(length=36), sa.ForeignKey("kpi_periods.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "entry_id",
            sa.String(length=36),
            sa.ForeignKey("kpi_leaderboard_entries.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("actor_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("delta_points", sa.Float(), nullable=False),
        sa.Column("previous_total", sa.Float(), nullable=False),
        sa.Column("new_total", sa.Float(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_kpi_adjustment_logs_period_id", "kpi_adjustment_logs", ["period_id"], unique=False)
    op.create_index("ix_kpi_adjustment_logs_entry_id", "kpi_adjustment_logs", ["entry_id"], unique=False)


def downgrade() -> None:
    op.drop_table("kpi_adjustment_logs")
    op.drop_table("kpi_reward_claims")
    op.drop_table("kpi_leaderboard_entries")
    op.drop_table("kpi_periods")
    op.drop_table("h3_cell_eligibility_overrides")
    op.drop_table("poi_quality_snapshots")

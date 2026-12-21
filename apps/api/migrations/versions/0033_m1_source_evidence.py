"""M1 source intake, immutable field claims, and optimistic review versions.

Revision ID: 0033_m1_source_evidence
Revises: 0033_digital_twin_assets, 0033_m3_chat_state
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0033_m1_source_evidence"
down_revision = ("0033_digital_twin_assets", "0033_m3_chat_state")
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("place_import_candidates", sa.Column("review_version", sa.Integer(), nullable=False, server_default="1"))
    document = sa.JSON().with_variant(JSONB(), "postgresql")
    op.create_table(
        "place_source_evidence",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("candidate_id", sa.String(36), sa.ForeignKey("place_import_candidates.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("external_id", sa.String(128), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("source_uri", sa.String(1000), nullable=False),
        sa.Column("source_type", sa.String(40), nullable=False),
        sa.Column("source_label", sa.String(180), nullable=False),
        sa.Column("license", sa.String(120)),
        sa.Column("usage_policy", sa.String(24), nullable=False),
        sa.Column("field_values", document, nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.Column("raw_snapshot", document, nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("submitted_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("reviewed_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("review_note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider", "external_id", "content_sha256", name="uq_place_source_snapshot"),
        sa.CheckConstraint("status IN ('pending', 'verified', 'rejected')", name="ck_place_source_status"),
        sa.CheckConstraint("usage_policy IN ('unknown', 'reference_only', 'redistributable')", name="ck_place_source_usage"),
    )
    op.create_index("ix_place_source_evidence_candidate_id", "place_source_evidence", ["candidate_id"])
    op.create_index("ix_place_source_evidence_status", "place_source_evidence", ["status"])


def downgrade() -> None:
    op.drop_table("place_source_evidence")
    op.drop_column("place_import_candidates", "review_version")

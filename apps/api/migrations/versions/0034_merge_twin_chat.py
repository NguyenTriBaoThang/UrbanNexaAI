"""Merge the independent Digital Twin and M3 chat migrations.

Both parents own their tables. Alembic applies any missing parent before
reconciling the revision records, including databases already at both heads.
"""

revision = "0034_merge_twin_chat"
down_revision = ("0033_digital_twin_assets", "0033_m3_chat_state")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

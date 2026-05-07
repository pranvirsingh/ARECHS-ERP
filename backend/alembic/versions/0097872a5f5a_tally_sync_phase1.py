"""tally_sync_phase1

Adds tally_sync_state, tally_voucher_review tables.
Adds tally_company_key to org_node.
Extends tally_link with master_id, alter_id, reference, is_cancelled, voucher_data.
Ensures in_tally / created_from_tally columns exist on ops_invoice / ops_dispatch_advice.

Revision ID: 0097872a5f5a
Revises: 7bb67df450c1
Create Date: 2026-04-29 14:36:51.998468

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB


# revision identifiers, used by Alembic.
revision: str = '0097872a5f5a'
down_revision: Union[str, None] = '7bb67df450c1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. org_node.tally_company_key
    op.add_column(
        "org_node",
        sa.Column("tally_company_key", sa.String(20), nullable=True),
    )
    op.create_index(
        "ux_org_node_tally_company_key",
        "org_node",
        ["tally_company_key"],
        unique=True,
        postgresql_where=sa.text("tally_company_key IS NOT NULL"),
    )

    # 2. ops_invoice + ops_dispatch_advice: ensure in_tally exists
    # (DB has it from prior unmodeled migration per CLAUDE.md but be defensive)
    op.execute("ALTER TABLE ops_invoice ADD COLUMN IF NOT EXISTS in_tally BOOLEAN NOT NULL DEFAULT false")
    op.execute("ALTER TABLE ops_dispatch_advice ADD COLUMN IF NOT EXISTS in_tally BOOLEAN NOT NULL DEFAULT false")
    # Add created_from_tally on ops_invoice — useful filter for orphan invoices Tally created
    op.execute("ALTER TABLE ops_invoice ADD COLUMN IF NOT EXISTS created_from_tally BOOLEAN NOT NULL DEFAULT false")

    # 3. Extend tally_link with master_id + alter_id + cancellation + reference + payload
    op.add_column("tally_link", sa.Column("tally_master_id", sa.String(64), nullable=True))
    op.add_column("tally_link", sa.Column("tally_alter_id", sa.BigInteger, nullable=True))
    op.add_column("tally_link", sa.Column("tally_reference", sa.String(255), nullable=True))
    op.add_column("tally_link", sa.Column("tally_is_cancelled", sa.Boolean, nullable=False, server_default=sa.text("false")))
    op.add_column("tally_link", sa.Column("voucher_data", JSONB, nullable=True))
    op.create_index(
        "ux_tally_link_master",
        "tally_link",
        ["org_node_id", "tally_master_id"],
        unique=True,
        postgresql_where=sa.text("tally_master_id IS NOT NULL"),
    )
    op.create_index(
        "ix_tally_link_alter",
        "tally_link",
        ["org_node_id", "tally_voucher_type", "tally_alter_id"],
    )

    # 4. tally_sync_state
    op.create_table(
        "tally_sync_state",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_node_id", UUID(as_uuid=True), sa.ForeignKey("org_node.id", ondelete="CASCADE"), nullable=False),
        sa.Column("voucher_type", sa.String(50), nullable=False),
        sa.Column("last_alter_id", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text, nullable=True),
        sa.Column("is_locked", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("org_node_id", "voucher_type", name="ux_tally_sync_state_node_type"),
    )

    # 5. tally_voucher_review (dead-letter queue)
    op.create_table(
        "tally_voucher_review",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_node_id", UUID(as_uuid=True), sa.ForeignKey("org_node.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tally_company_key", sa.String(20), nullable=False),
        sa.Column("voucher_type", sa.String(50), nullable=False),
        sa.Column("tally_master_id", sa.String(64), nullable=False),
        sa.Column("tally_alter_id", sa.BigInteger, nullable=False),
        sa.Column("voucher_number", sa.String(100), nullable=True),
        sa.Column("voucher_date", sa.Date, nullable=True),
        sa.Column("party", sa.String(255), nullable=True),
        sa.Column("amount", sa.Numeric(18, 2), nullable=True),
        sa.Column("reference", sa.String(255), nullable=True),
        sa.Column("voucher_data", JSONB, nullable=False),
        sa.Column("reason", sa.String(50), nullable=False),  # no_reference|ref_not_found|duplicate_invoice|conflict
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by_user_id", UUID(as_uuid=True), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resolution_action", sa.String(50), nullable=True),  # manual_link|create_da|ignore|reprocess
        sa.Column("resolution_target_id", UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("org_node_id", "tally_master_id", name="ux_tally_voucher_review_node_master"),
        sa.CheckConstraint(
            "reason IN ('no_reference','ref_not_found','duplicate_invoice','conflict')",
            name="ck_tally_voucher_review_reason",
        ),
        sa.CheckConstraint(
            "resolution_action IS NULL OR resolution_action IN ('manual_link','create_da','ignore','reprocess')",
            name="ck_tally_voucher_review_action",
        ),
    )
    op.create_index(
        "ix_tally_voucher_review_unresolved",
        "tally_voucher_review",
        ["resolved_at"],
        postgresql_where=sa.text("resolved_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_tally_voucher_review_unresolved", table_name="tally_voucher_review")
    op.drop_table("tally_voucher_review")
    op.drop_table("tally_sync_state")
    op.drop_index("ix_tally_link_alter", table_name="tally_link")
    op.drop_index("ux_tally_link_master", table_name="tally_link")
    op.drop_column("tally_link", "voucher_data")
    op.drop_column("tally_link", "tally_is_cancelled")
    op.drop_column("tally_link", "tally_reference")
    op.drop_column("tally_link", "tally_alter_id")
    op.drop_column("tally_link", "tally_master_id")
    # created_from_tally was added by this migration — drop it on downgrade
    op.execute("ALTER TABLE ops_invoice DROP COLUMN IF EXISTS created_from_tally")
    # Do NOT drop in_tally — it predates this migration and other code depends on it
    op.drop_index("ux_org_node_tally_company_key", table_name="org_node")
    op.drop_column("org_node", "tally_company_key")

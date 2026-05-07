"""tally_voucher_review + tally_link multi-FY support

Same per-FY isolation pattern d4e5f6a7b8c9 applied to tally_sync_state — extend
to the two voucher tables that still have (org_node_id, tally_master_id) unique
constraints. Tally master_id is sequential per Tally COMPANY FILE, not per
legal entity. RMCPL_2425 and RMCPL_2526 will both produce master_ids in the
same numeric range; if they share an org_node (Option A — same legal entity,
multiple Tally books), the old PK collides on FY24-25 backfill.

Changes:
1. tally_link: add `tally_company_key` (varchar(30), NOT NULL). Backfill from
   the legacy org_node.tally_company_key, mapping to the corresponding FY25-26
   key (matches how d4e5f6a7b8c9 backfilled tally_sync_state).
2. tally_link: drop ux_tally_link_master (org_node_id, tally_master_id) PARTIAL.
   Add ux_tally_link_master (org_node_id, tally_company_key, tally_master_id)
   PARTIAL WHERE tally_master_id IS NOT NULL.
3. tally_voucher_review: drop ux_tally_voucher_review_node_master
   (org_node_id, tally_master_id). Add (org_node_id, tally_company_key,
   tally_master_id) — that column already exists and is NOT NULL.

After this migration, FY24-25 backfill (--company RMCPL_2425) lands in a
disjoint constraint bucket from existing FY25-26 rows. No collisions.

Revision ID: e7f8a9b0c1d2
Revises: c06863b524c8
Create Date: 2026-05-07 11:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e7f8a9b0c1d2"
down_revision: Union[str, None] = "c06863b524c8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ----------------------------------------------------------------
    # 1. tally_link: add tally_company_key with backfill
    # ----------------------------------------------------------------
    op.add_column(
        "tally_link",
        sa.Column(
            "tally_company_key",
            sa.String(30),
            nullable=False,
            server_default="",
        ),
    )

    # Backfill from legacy org_node.tally_company_key. The 49,795 existing
    # rows predate per-FY differentiation and were all written under the
    # current-FY bucket (RMCPL_2526 / SCPL_2526). Map accordingly.
    op.execute("""
        UPDATE tally_link l
        SET tally_company_key = CASE n.tally_company_key
            WHEN 'RMCPL' THEN 'RMCPL_2526'
            WHEN 'SCPL'  THEN 'SCPL_2526'
            WHEN 'CETL'  THEN 'CETL'
            ELSE COALESCE(n.tally_company_key, '')
        END
        FROM org_node n
        WHERE l.org_node_id = n.id
    """)

    # Drop the server_default now that all rows are populated.
    op.alter_column("tally_link", "tally_company_key", server_default=None)

    # ----------------------------------------------------------------
    # 2. tally_link: swap unique constraint
    # ----------------------------------------------------------------
    op.drop_index("ux_tally_link_master", table_name="tally_link")
    op.create_index(
        "ux_tally_link_master",
        "tally_link",
        ["org_node_id", "tally_company_key", "tally_master_id"],
        unique=True,
        postgresql_where=sa.text("tally_master_id IS NOT NULL"),
    )

    # ----------------------------------------------------------------
    # 3. tally_voucher_review: swap unique constraint
    # ----------------------------------------------------------------
    op.drop_constraint(
        "ux_tally_voucher_review_node_master",
        "tally_voucher_review",
        type_="unique",
    )
    op.create_unique_constraint(
        "ux_tally_voucher_review_node_master",
        "tally_voucher_review",
        ["org_node_id", "tally_company_key", "tally_master_id"],
    )


def downgrade() -> None:
    # Reverse 3. tally_voucher_review constraint
    op.drop_constraint(
        "ux_tally_voucher_review_node_master",
        "tally_voucher_review",
        type_="unique",
    )
    op.create_unique_constraint(
        "ux_tally_voucher_review_node_master",
        "tally_voucher_review",
        ["org_node_id", "tally_master_id"],
    )

    # Reverse 2. tally_link unique constraint
    op.drop_index("ux_tally_link_master", table_name="tally_link")
    op.create_index(
        "ux_tally_link_master",
        "tally_link",
        ["org_node_id", "tally_master_id"],
        unique=True,
        postgresql_where=sa.text("tally_master_id IS NOT NULL"),
    )

    # Reverse 1. drop tally_company_key from tally_link
    op.drop_column("tally_link", "tally_company_key")

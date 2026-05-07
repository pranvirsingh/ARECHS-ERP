"""tally sync multi-FY support

- Add org_node.tally_company_keys (jsonb array) so one legal entity can map to
  multiple Tally companies (per-FY books, e.g. RMCPL → [RMCPL_2526, RMCPL_2425]).
- Add tally_sync_state.tally_company_key so cursors track per-FY ALTERID.
- Replace unique (org_node_id, voucher_type) with (org_node_id, tally_company_key, voucher_type).
- Reset last_alter_id to 0 so backfill re-pulls everything.

Revision ID: d4e5f6a7b8c9
Revises: 0097872a5f5a
Create Date: 2026-04-30 13:10:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, None] = "0097872a5f5a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. org_node.tally_company_keys (jsonb array, default '[]')
    op.add_column(
        "org_node",
        sa.Column(
            "tally_company_keys",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )

    # Backfill: RMCPL → 2 keys, SCPL → 2 keys, CETL → 1 key.
    # Match by existing tally_company_key.
    op.execute("""
        UPDATE org_node
        SET tally_company_keys = '["RMCPL_2526","RMCPL_2425"]'::jsonb
        WHERE tally_company_key = 'RMCPL'
    """)
    op.execute("""
        UPDATE org_node
        SET tally_company_keys = '["SCPL_2526","SCPL_2425"]'::jsonb
        WHERE tally_company_key = 'SCPL'
    """)
    op.execute("""
        UPDATE org_node
        SET tally_company_keys = '["CETL"]'::jsonb
        WHERE tally_company_key = 'CETL'
    """)

    # 2. tally_sync_state.tally_company_key + new unique
    op.add_column(
        "tally_sync_state",
        sa.Column("tally_company_key", sa.String(30), nullable=False, server_default=""),
    )

    # Backfill existing rows with the legacy key from org_node.tally_company_key,
    # mapped to the current-FY key so the cursor lives under the right bucket.
    op.execute("""
        UPDATE tally_sync_state s
        SET tally_company_key = CASE n.tally_company_key
            WHEN 'RMCPL' THEN 'RMCPL_2526'
            WHEN 'SCPL'  THEN 'SCPL_2526'
            WHEN 'CETL'  THEN 'CETL'
            ELSE COALESCE(n.tally_company_key, '')
        END
        FROM org_node n
        WHERE s.org_node_id = n.id
    """)

    # Reset cursors so backfill re-pulls everything.
    op.execute("UPDATE tally_sync_state SET last_alter_id = 0")

    op.drop_constraint("ux_tally_sync_state_node_type", "tally_sync_state", type_="unique")
    op.create_unique_constraint(
        "ux_tally_sync_state_node_company_type",
        "tally_sync_state",
        ["org_node_id", "tally_company_key", "voucher_type"],
    )

    # Drop the server_default now that all rows are populated.
    op.alter_column("tally_sync_state", "tally_company_key", server_default=None)


def downgrade() -> None:
    op.drop_constraint(
        "ux_tally_sync_state_node_company_type", "tally_sync_state", type_="unique"
    )
    op.create_unique_constraint(
        "ux_tally_sync_state_node_type",
        "tally_sync_state",
        ["org_node_id", "voucher_type"],
    )
    op.drop_column("tally_sync_state", "tally_company_key")
    op.drop_column("org_node", "tally_company_keys")

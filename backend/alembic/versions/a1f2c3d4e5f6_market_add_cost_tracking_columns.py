"""market: add cost tracking columns to source_run

Revision ID: a1f2c3d4e5f6
Revises: 0d2ce67394bb
Create Date: 2026-04-17 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1f2c3d4e5f6'
down_revision: Union[str, None] = '0d2ce67394bb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add Apify-specific tracking columns
    op.add_column('market_source_run', sa.Column('apify_run_id', sa.String(length=50), nullable=True))
    op.add_column('market_source_run', sa.Column('apify_dataset_id', sa.String(length=50), nullable=True))
    op.add_column('market_source_run', sa.Column('cost_usd', sa.Numeric(precision=10, scale=4), nullable=True))
    op.add_column('market_source_run', sa.Column('estimated_cost_usd', sa.Numeric(precision=10, scale=4), nullable=True))
    op.add_column('market_source_run', sa.Column('leads_requested', sa.Integer(), nullable=True))
    # Add Apollo-specific tracking columns
    op.add_column('market_source_run', sa.Column('apollo_pages_fetched', sa.Integer(), nullable=True))
    op.add_column('market_source_run', sa.Column('apollo_key_used', sa.String(length=30), nullable=True))


def downgrade() -> None:
    op.drop_column('market_source_run', 'apollo_key_used')
    op.drop_column('market_source_run', 'apollo_pages_fetched')
    op.drop_column('market_source_run', 'leads_requested')
    op.drop_column('market_source_run', 'estimated_cost_usd')
    op.drop_column('market_source_run', 'cost_usd')
    op.drop_column('market_source_run', 'apify_dataset_id')
    op.drop_column('market_source_run', 'apify_run_id')

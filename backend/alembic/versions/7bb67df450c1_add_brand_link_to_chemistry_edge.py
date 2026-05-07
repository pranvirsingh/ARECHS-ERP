"""add brand link to chemistry edge

Revision ID: 7bb67df450c1
Revises: 2203af77fd54
Create Date: 2026-04-28 17:26:06.252220

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7bb67df450c1'
down_revision: Union[str, None] = '2203af77fd54'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('market_chemistry_edge', sa.Column('business_unit_id', sa.UUID(), nullable=True))
    op.create_index(op.f('ix_market_chemistry_edge_business_unit_id'), 'market_chemistry_edge', ['business_unit_id'], unique=False)
    op.create_foreign_key(None, 'market_chemistry_edge', 'market_business_unit', ['business_unit_id'], ['id'])


def downgrade() -> None:
    op.drop_constraint(None, 'market_chemistry_edge', type_='foreignkey')
    op.drop_index(op.f('ix_market_chemistry_edge_business_unit_id'), table_name='market_chemistry_edge')
    op.drop_column('market_chemistry_edge', 'business_unit_id')

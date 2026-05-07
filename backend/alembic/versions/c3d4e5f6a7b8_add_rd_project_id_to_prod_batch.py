"""add rd_project_id to prod_batch

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-04-22 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('prod_batch', sa.Column('rd_project_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_index('ix_prod_batch_rd_project_id', 'prod_batch', ['rd_project_id'])


def downgrade() -> None:
    op.drop_index('ix_prod_batch_rd_project_id', table_name='prod_batch')
    op.drop_column('prod_batch', 'rd_project_id')

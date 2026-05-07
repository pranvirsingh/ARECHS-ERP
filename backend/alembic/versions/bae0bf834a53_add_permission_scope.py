"""add permission scope

Revision ID: bae0bf834a53
Revises: d4e5f6a7b8c9
Create Date: 2026-05-04 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'bae0bf834a53'
down_revision = 'd4e5f6a7b8c9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('permission', sa.Column('scope', sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column('permission', 'scope')

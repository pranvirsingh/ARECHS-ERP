"""add must_change_password to user

Revision ID: c06863b524c8
Revises: bae0bf834a53
Create Date: 2026-05-06 14:32:20.074810

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c06863b524c8'
down_revision: Union[str, None] = 'bae0bf834a53'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'user',
        sa.Column(
            'must_change_password',
            sa.Boolean(),
            server_default='false',
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column('user', 'must_change_password')

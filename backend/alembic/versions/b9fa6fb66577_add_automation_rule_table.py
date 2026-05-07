"""add automation_rule table

Revision ID: b9fa6fb66577
Revises: 21091aeb6939
Create Date: 2026-04-23 11:15:41.988719

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'b9fa6fb66577'
down_revision: Union[str, None] = '21091aeb6939'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('automation_rule',
    sa.Column('company_id', sa.UUID(), nullable=True),
    sa.Column('rule_key', sa.String(length=100), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('trigger_module', sa.String(length=50), nullable=False),
    sa.Column('trigger_event', sa.String(length=100), nullable=False),
    sa.Column('action_module', sa.String(length=50), nullable=False),
    sa.Column('action_type', sa.String(length=100), nullable=False),
    sa.Column('is_enabled', sa.Boolean(), nullable=False),
    sa.Column('priority', sa.Integer(), nullable=False),
    sa.Column('category', sa.String(length=50), nullable=False),
    sa.Column('effort_estimate', sa.String(length=50), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['company_id'], ['org_node.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_automation_rule_company_id'), 'automation_rule', ['company_id'], unique=False)
    op.create_index(op.f('ix_automation_rule_rule_key'), 'automation_rule', ['rule_key'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_automation_rule_rule_key'), table_name='automation_rule')
    op.drop_index(op.f('ix_automation_rule_company_id'), table_name='automation_rule')
    op.drop_table('automation_rule')

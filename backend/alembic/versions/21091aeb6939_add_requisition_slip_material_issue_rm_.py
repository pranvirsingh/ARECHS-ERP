"""add requisition slip material issue rm voucher and qc incoming rm fields

Revision ID: 21091aeb6939
Revises: c3d4e5f6a7b8
Create Date: 2026-04-22 16:54:25.202701

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '21091aeb6939'
down_revision: Union[str, None] = 'c3d4e5f6a7b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- New tables ---
    op.create_table('prod_requisition_slip',
    sa.Column('org_node_id', sa.UUID(), nullable=False),
    sa.Column('slip_no', sa.String(length=50), nullable=False),
    sa.Column('batch_id', sa.UUID(), nullable=False),
    sa.Column('recipe_id', sa.UUID(), nullable=True),
    sa.Column('status', sa.String(length=30), nullable=False),
    sa.Column('slip_date', sa.Date(), nullable=False),
    sa.Column('remarks', sa.Text(), nullable=True),
    sa.Column('acknowledged_by', sa.UUID(), nullable=True),
    sa.Column('acknowledged_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('updated_by', sa.UUID(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['acknowledged_by'], ['user.id'], ),
    sa.ForeignKeyConstraint(['batch_id'], ['prod_batch.id'], ),
    sa.ForeignKeyConstraint(['created_by'], ['user.id'], ),
    sa.ForeignKeyConstraint(['org_node_id'], ['org_node.id'], ),
    sa.ForeignKeyConstraint(['recipe_id'], ['prod_recipe.id'], ),
    sa.ForeignKeyConstraint(['updated_by'], ['user.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_prod_requisition_slip_batch_id'), 'prod_requisition_slip', ['batch_id'], unique=False)
    op.create_index(op.f('ix_prod_requisition_slip_org_node_id'), 'prod_requisition_slip', ['org_node_id'], unique=False)
    op.create_index(op.f('ix_prod_requisition_slip_slip_no'), 'prod_requisition_slip', ['slip_no'], unique=True)
    op.create_index(op.f('ix_prod_requisition_slip_status'), 'prod_requisition_slip', ['status'], unique=False)

    op.create_table('prod_requisition_slip_item',
    sa.Column('org_node_id', sa.UUID(), nullable=False),
    sa.Column('slip_id', sa.UUID(), nullable=False),
    sa.Column('raw_material_name', sa.String(length=255), nullable=False),
    sa.Column('raw_material_id', sa.String(length=50), nullable=True),
    sa.Column('required_qty', sa.Numeric(precision=12, scale=3), nullable=False),
    sa.Column('issued_qty', sa.Numeric(precision=12, scale=3), nullable=True),
    sa.Column('unit', sa.String(length=20), nullable=True),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['user.id'], ),
    sa.ForeignKeyConstraint(['org_node_id'], ['org_node.id'], ),
    sa.ForeignKeyConstraint(['slip_id'], ['prod_requisition_slip.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_prod_requisition_slip_item_slip_id'), 'prod_requisition_slip_item', ['slip_id'], unique=False)

    op.create_table('prod_material_issue',
    sa.Column('org_node_id', sa.UUID(), nullable=False),
    sa.Column('issue_no', sa.String(length=50), nullable=False),
    sa.Column('slip_id', sa.UUID(), nullable=False),
    sa.Column('batch_id', sa.UUID(), nullable=False),
    sa.Column('issue_date', sa.Date(), nullable=False),
    sa.Column('status', sa.String(length=30), nullable=False),
    sa.Column('godown_id', sa.UUID(), nullable=True),
    sa.Column('remarks', sa.Text(), nullable=True),
    sa.Column('issued_by', sa.UUID(), nullable=True),
    sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('updated_by', sa.UUID(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['batch_id'], ['prod_batch.id'], ),
    sa.ForeignKeyConstraint(['created_by'], ['user.id'], ),
    sa.ForeignKeyConstraint(['issued_by'], ['user.id'], ),
    sa.ForeignKeyConstraint(['org_node_id'], ['org_node.id'], ),
    sa.ForeignKeyConstraint(['slip_id'], ['prod_requisition_slip.id'], ),
    sa.ForeignKeyConstraint(['updated_by'], ['user.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_prod_material_issue_batch_id'), 'prod_material_issue', ['batch_id'], unique=False)
    op.create_index(op.f('ix_prod_material_issue_issue_no'), 'prod_material_issue', ['issue_no'], unique=True)
    op.create_index(op.f('ix_prod_material_issue_org_node_id'), 'prod_material_issue', ['org_node_id'], unique=False)
    op.create_index(op.f('ix_prod_material_issue_slip_id'), 'prod_material_issue', ['slip_id'], unique=False)

    op.create_table('prod_material_issue_item',
    sa.Column('org_node_id', sa.UUID(), nullable=False),
    sa.Column('issue_id', sa.UUID(), nullable=False),
    sa.Column('raw_material_name', sa.String(length=255), nullable=False),
    sa.Column('raw_material_id', sa.String(length=50), nullable=True),
    sa.Column('issued_qty', sa.Numeric(precision=12, scale=3), nullable=False),
    sa.Column('unit', sa.String(length=20), nullable=True),
    sa.Column('ar_number', sa.String(length=50), nullable=True),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['user.id'], ),
    sa.ForeignKeyConstraint(['issue_id'], ['prod_material_issue.id'], ),
    sa.ForeignKeyConstraint(['org_node_id'], ['org_node.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_prod_material_issue_item_issue_id'), 'prod_material_issue_item', ['issue_id'], unique=False)

    op.create_table('prod_rm_issue_voucher',
    sa.Column('org_node_id', sa.UUID(), nullable=False),
    sa.Column('voucher_no', sa.String(length=50), nullable=False),
    sa.Column('material_issue_id', sa.UUID(), nullable=False),
    sa.Column('voucher_date', sa.Date(), nullable=False),
    sa.Column('voucher_type', sa.String(length=50), nullable=False),
    sa.Column('total_value', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('in_tally', sa.Boolean(), nullable=False),
    sa.Column('tally_voucher_number', sa.String(length=100), nullable=True),
    sa.Column('remarks', sa.Text(), nullable=True),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('updated_by', sa.UUID(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['user.id'], ),
    sa.ForeignKeyConstraint(['material_issue_id'], ['prod_material_issue.id'], ),
    sa.ForeignKeyConstraint(['org_node_id'], ['org_node.id'], ),
    sa.ForeignKeyConstraint(['updated_by'], ['user.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('material_issue_id')
    )
    op.create_index(op.f('ix_prod_rm_issue_voucher_org_node_id'), 'prod_rm_issue_voucher', ['org_node_id'], unique=False)
    op.create_index(op.f('ix_prod_rm_issue_voucher_voucher_no'), 'prod_rm_issue_voucher', ['voucher_no'], unique=True)

    # --- New columns on existing qc_batch_test table ---
    op.add_column('qc_batch_test', sa.Column('test_type', sa.String(length=30), server_default='production', nullable=False))
    op.add_column('qc_batch_test', sa.Column('ar_number', sa.String(length=50), nullable=True))
    op.add_column('qc_batch_test', sa.Column('grn_id', sa.UUID(), nullable=True))
    op.add_column('qc_batch_test', sa.Column('raw_material_spec_id', sa.UUID(), nullable=True))
    op.create_index(op.f('ix_qc_batch_test_ar_number'), 'qc_batch_test', ['ar_number'], unique=False)
    op.create_foreign_key('fk_qc_batch_test_rm_spec', 'qc_batch_test', 'qc_raw_material_spec', ['raw_material_spec_id'], ['id'])


def downgrade() -> None:
    # --- Drop new columns from qc_batch_test ---
    op.drop_constraint('fk_qc_batch_test_rm_spec', 'qc_batch_test', type_='foreignkey')
    op.drop_index(op.f('ix_qc_batch_test_ar_number'), table_name='qc_batch_test')
    op.drop_column('qc_batch_test', 'raw_material_spec_id')
    op.drop_column('qc_batch_test', 'grn_id')
    op.drop_column('qc_batch_test', 'ar_number')
    op.drop_column('qc_batch_test', 'test_type')

    # --- Drop new tables ---
    op.drop_index(op.f('ix_prod_rm_issue_voucher_voucher_no'), table_name='prod_rm_issue_voucher')
    op.drop_index(op.f('ix_prod_rm_issue_voucher_org_node_id'), table_name='prod_rm_issue_voucher')
    op.drop_table('prod_rm_issue_voucher')
    op.drop_index(op.f('ix_prod_material_issue_item_issue_id'), table_name='prod_material_issue_item')
    op.drop_table('prod_material_issue_item')
    op.drop_index(op.f('ix_prod_requisition_slip_item_slip_id'), table_name='prod_requisition_slip_item')
    op.drop_table('prod_requisition_slip_item')
    op.drop_index(op.f('ix_prod_material_issue_slip_id'), table_name='prod_material_issue')
    op.drop_index(op.f('ix_prod_material_issue_org_node_id'), table_name='prod_material_issue')
    op.drop_index(op.f('ix_prod_material_issue_issue_no'), table_name='prod_material_issue')
    op.drop_index(op.f('ix_prod_material_issue_batch_id'), table_name='prod_material_issue')
    op.drop_table('prod_material_issue')
    op.drop_index(op.f('ix_prod_requisition_slip_status'), table_name='prod_requisition_slip')
    op.drop_index(op.f('ix_prod_requisition_slip_slip_no'), table_name='prod_requisition_slip')
    op.drop_index(op.f('ix_prod_requisition_slip_org_node_id'), table_name='prod_requisition_slip')
    op.drop_index(op.f('ix_prod_requisition_slip_batch_id'), table_name='prod_requisition_slip')
    op.drop_table('prod_requisition_slip')

"""add market_cosmetic_product staging table

Revision ID: 2203af77fd54
Revises: b9fa6fb66577
Create Date: 2026-04-24 10:26:07.498992

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '2203af77fd54'
down_revision: Union[str, None] = 'b9fa6fb66577'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('market_cosmetic_product',
    sa.Column('source_type', sa.String(length=30), nullable=False),
    sa.Column('source_id', sa.String(length=100), nullable=True),
    sa.Column('source_url', sa.Text(), nullable=True),
    sa.Column('product_name', sa.String(length=500), nullable=True),
    sa.Column('brand', sa.String(length=255), nullable=True),
    sa.Column('quantity', sa.String(length=100), nullable=True),
    sa.Column('categories', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('categories_text', sa.Text(), nullable=True),
    sa.Column('labels', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('packaging', sa.String(length=255), nullable=True),
    sa.Column('countries', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('manufacturing_places', sa.Text(), nullable=True),
    sa.Column('ingredients_text', sa.Text(), nullable=True),
    sa.Column('ingredients_parsed', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('ingredients_count', sa.Integer(), nullable=True),
    sa.Column('ingredients_tags', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('image_url', sa.Text(), nullable=True),
    sa.Column('image_ingredients_url', sa.Text(), nullable=True),
    sa.Column('completeness', sa.Numeric(precision=4, scale=2), nullable=True),
    sa.Column('data_quality_tags', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('ingredients_analysis_tags', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('matched_molecules', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('match_count', sa.Integer(), nullable=False),
    sa.Column('is_promoted', sa.Boolean(), nullable=False),
    sa.Column('promoted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('resolved_company_id', sa.UUID(), nullable=True),
    sa.Column('resolution_method', sa.String(length=30), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['resolved_company_id'], ['market_company.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_cosmetic_product_brand', 'market_cosmetic_product', ['brand'], unique=False)
    op.create_index('ix_cosmetic_product_match_count', 'market_cosmetic_product', ['match_count'], unique=False)
    op.create_index('ix_cosmetic_product_source', 'market_cosmetic_product', ['source_type', 'source_id'], unique=True)


def downgrade() -> None:
    op.drop_index('ix_cosmetic_product_source', table_name='market_cosmetic_product')
    op.drop_index('ix_cosmetic_product_match_count', table_name='market_cosmetic_product')
    op.drop_index('ix_cosmetic_product_brand', table_name='market_cosmetic_product')
    op.drop_table('market_cosmetic_product')

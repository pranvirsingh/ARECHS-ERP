"""add market_company relationship_type

Revision ID: g2h3i4j5k6l7
Revises: f1g2h3i4j5k6
Create Date: 2026-05-07 19:24:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "g2h3i4j5k6l7"
down_revision = "f1g2h3i4j5k6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "market_company",
        sa.Column(
            "relationship_type",
            sa.String(length=30),
            nullable=True,
            server_default="prospect",
        ),
    )
    op.alter_column("market_company", "relationship_type", server_default=None)


def downgrade() -> None:
    op.drop_column("market_company", "relationship_type")

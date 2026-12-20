"""add bid_strategy_bands (월간 추천 사정율 밴드)

Revision ID: s0a1b2c3d4e5
Revises: r9b0c1d2e3f4
Create Date: 2026-12-20 22:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 's0a1b2c3d4e5'
down_revision = 'r9b0c1d2e3f4'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'bid_strategy_bands',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('computed_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('window_from', sa.String(12), nullable=False),
        sa.Column('window_to', sa.String(12), nullable=False),
        sa.Column('sample_bids', sa.Integer(), nullable=False),
        sa.Column('low_ratio', sa.Float(), nullable=False),
        sa.Column('high_ratio', sa.Float(), nullable=False),
        sa.Column('target_ratio', sa.Float(), nullable=False),
        sa.Column('applied', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('active_edge', sa.Float(), nullable=True),
        sa.Column('best_low_ratio', sa.Float(), nullable=True),
        sa.Column('best_high_ratio', sa.Float(), nullable=True),
        sa.Column('best_edge', sa.Float(), nullable=True),
        sa.Column('center_edge', sa.Float(), nullable=True),
        sa.Column('report', postgresql.JSONB(), nullable=True),
    )
    op.create_index('ix_bid_strategy_bands_computed_at', 'bid_strategy_bands', ['computed_at'])


def downgrade() -> None:
    op.drop_index('ix_bid_strategy_bands_computed_at', table_name='bid_strategy_bands')
    op.drop_table('bid_strategy_bands')

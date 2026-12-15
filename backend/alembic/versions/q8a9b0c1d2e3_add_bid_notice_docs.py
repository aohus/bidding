"""add bid_notice_docs (입찰공고문 본문 스캔 결과)

Revision ID: q8a9b0c1d2e3
Revises: p7f8a9b0c1d2
Create Date: 2026-12-15 15:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'q8a9b0c1d2e3'
down_revision = 'p7f8a9b0c1d2'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'bid_notice_docs',
        sa.Column('bid_ntce_no', sa.String(50), nullable=False),
        sa.Column('bid_ntce_ord', sa.String(10), nullable=False, server_default='000'),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('text_compact', sa.Text(), nullable=True),
        sa.Column('source_file_nm', sa.String(500), nullable=True),
        sa.Column('error', sa.String(200), nullable=True),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('scanned_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('bid_ntce_no', 'bid_ntce_ord'),
    )


def downgrade() -> None:
    op.drop_table('bid_notice_docs')

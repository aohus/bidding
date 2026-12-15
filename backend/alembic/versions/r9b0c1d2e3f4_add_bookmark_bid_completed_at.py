"""add user_bookmarks.bid_completed_at (개찰결과 알림 커서용)

Revision ID: r9b0c1d2e3f4
Revises: q8a9b0c1d2e3
Create Date: 2026-12-15 16:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'r9b0c1d2e3f4'
down_revision = 'q8a9b0c1d2e3'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 기존 투찰완료 북마크는 NULL → 알림 시각은 개찰결과 확보 시각을 따른다.
    op.add_column(
        'user_bookmarks',
        sa.Column('bid_completed_at', sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('user_bookmarks', 'bid_completed_at')

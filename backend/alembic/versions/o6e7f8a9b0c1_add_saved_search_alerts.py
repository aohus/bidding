"""add saved_searches alert columns (신규공고 알림 토글·개인 규칙)

Revision ID: o6e7f8a9b0c1
Revises: n5d6e7f8a9b0
Create Date: 2026-12-15 13:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'o6e7f8a9b0c1'
down_revision = 'n5d6e7f8a9b0'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'saved_searches',
        sa.Column('alert_enabled', sa.Boolean(), nullable=False, server_default='false'),
    )
    op.add_column(
        'saved_searches',
        sa.Column('alert_enabled_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        'saved_searches',
        sa.Column('alert_rules', postgresql.JSONB(), nullable=False, server_default='{}'),
    )


def downgrade() -> None:
    op.drop_column('saved_searches', 'alert_rules')
    op.drop_column('saved_searches', 'alert_enabled_at')
    op.drop_column('saved_searches', 'alert_enabled')

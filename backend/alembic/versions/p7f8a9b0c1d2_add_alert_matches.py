"""add alert_matches (신규공고 알림 매칭 기록)

Revision ID: p7f8a9b0c1d2
Revises: o6e7f8a9b0c1
Create Date: 2026-12-15 14:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'p7f8a9b0c1d2'
down_revision = 'o6e7f8a9b0c1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'alert_matches',
        sa.Column('match_id', sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            'search_id',
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey('saved_searches.search_id', ondelete='CASCADE'),
            nullable=False,
        ),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('bid_ntce_no', sa.String(50), nullable=False),
        sa.Column('bid_ntce_ord', sa.String(10), nullable=False),
        sa.Column('doc_check', sa.String(20), nullable=True),
        sa.Column(
            'matched_at',
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.clock_timestamp(),
        ),
        sa.UniqueConstraint(
            'search_id', 'bid_ntce_no', 'bid_ntce_ord', name='uq_alert_matches_search_notice'
        ),
    )
    op.create_index('ix_alert_matches_user_match', 'alert_matches', ['user_id', 'match_id'])


def downgrade() -> None:
    op.drop_index('ix_alert_matches_user_match', table_name='alert_matches')
    op.drop_table('alert_matches')

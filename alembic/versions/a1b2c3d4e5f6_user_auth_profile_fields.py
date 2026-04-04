"""user auth and profile fields

Revision ID: a1b2c3d4e5f6
Revises: 615d6d702c5d
Create Date: 2026-04-04 10:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = 'a1b2c3d4e5f6'
down_revision = '615d6d702c5d'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # password_hash nullable yap (Google-only kullanıcılar için)
    op.alter_column('users', 'password_hash', nullable=True)

    # Yeni sütunlar
    op.add_column('users', sa.Column('google_id', sa.String(128), nullable=True))
    op.add_column('users', sa.Column('reading_goal_daily', sa.Integer(), nullable=False, server_default='2'))
    op.add_column('users', sa.Column('notification_hour', sa.Integer(), nullable=True))
    op.add_column('users', sa.Column('token_version', sa.Integer(), nullable=False, server_default='1'))

    op.create_unique_constraint('uq_users_google_id', 'users', ['google_id'])
    op.create_index('ix_users_google_id', 'users', ['google_id'])


def downgrade() -> None:
    op.drop_index('ix_users_google_id', table_name='users')
    op.drop_constraint('uq_users_google_id', 'users', type_='unique')
    op.drop_column('users', 'token_version')
    op.drop_column('users', 'notification_hour')
    op.drop_column('users', 'reading_goal_daily')
    op.drop_column('users', 'google_id')
    op.alter_column('users', 'password_hash', nullable=False)

"""listing state and email verification (v1.0, D1, D4, D9, D10, D12, D14)

Revision ID: 72ed70e9e4f7
Revises: f4629e755fb7
Create Date: 2026-12-02 10:57:33.943886

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '72ed70e9e4f7'
down_revision: Union[str, Sequence[str], None] = 'f4629e755fb7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('email_verifications',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('token_hash', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash')
    )
    op.add_column('notifications', sa.Column('kind', sa.Text(), server_default=sa.text("'price_alert'"), nullable=False))
    op.add_column('notifications', sa.Column('verification_id', sa.Integer(), nullable=True))
    op.add_column('notifications', sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.alter_column('notifications', 'watch_id',
               existing_type=sa.INTEGER(),
               nullable=True)
    op.alter_column('notifications', 'offer_id',
               existing_type=sa.INTEGER(),
               nullable=True)
    op.alter_column('notifications', 'alert_cycle',
               existing_type=sa.INTEGER(),
               nullable=True)
    op.alter_column('notifications', 'price',
               existing_type=sa.NUMERIC(precision=12, scale=2),
               nullable=True)
    op.alter_column('notifications', 'currency',
               existing_type=sa.VARCHAR(length=3),
               nullable=True)
    op.create_unique_constraint('uq_notifications_verification', 'notifications', ['verification_id'])
    op.create_foreign_key('fk_notifications_verification', 'notifications', 'email_verifications', ['verification_id'], ['id'], ondelete='CASCADE')
    op.add_column('offers', sa.Column('is_listed', sa.Boolean(), server_default=sa.text('true'), nullable=False))
    op.add_column('offers', sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE offers SET last_seen_at = last_checked_at")  # v1.0 D14
    op.create_check_constraint('ck_notifications_kind', 'notifications', "kind IN ('price_alert', 'verify')")
    op.create_check_constraint(
        'ck_notifications_kind_fields', 'notifications',
        "(kind = 'price_alert' AND watch_id IS NOT NULL AND offer_id IS NOT NULL "
        "AND alert_cycle IS NOT NULL AND price IS NOT NULL AND currency IS NOT NULL "
        "AND verification_id IS NULL) OR "
        "(kind = 'verify' AND verification_id IS NOT NULL AND watch_id IS NULL "
        "AND offer_id IS NULL AND alert_cycle IS NULL AND price IS NULL AND currency IS NULL)")
    op.create_index('ix_offers_store_listed', 'offers', ['store_id', 'is_listed'], unique=False)
    op.add_column('source_runs', sa.Column('delisted', sa.Integer(), nullable=True))
    op.add_column('source_runs', sa.Column('delist_skipped_reason', sa.Text(), nullable=True))
    op.add_column('stores', sa.Column('last_full_scan_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('users', sa.Column('email_verified_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('users', 'email_verified_at')
    op.drop_column('stores', 'last_full_scan_at')
    op.drop_column('source_runs', 'delist_skipped_reason')
    op.drop_column('source_runs', 'delisted')
    op.drop_index('ix_offers_store_listed', table_name='offers')
    op.drop_column('offers', 'last_seen_at')
    op.drop_column('offers', 'is_listed')
    # D14: las filas `verify` no caben en el esquema anterior.
    op.execute("DELETE FROM notifications WHERE kind = 'verify'")
    op.drop_constraint('ck_notifications_kind_fields', 'notifications', type_='check')
    op.drop_constraint('ck_notifications_kind', 'notifications', type_='check')
    op.drop_constraint('fk_notifications_verification', 'notifications', type_='foreignkey')
    op.drop_constraint('uq_notifications_verification', 'notifications', type_='unique')
    op.alter_column('notifications', 'currency',
               existing_type=sa.VARCHAR(length=3),
               nullable=False)
    op.alter_column('notifications', 'price',
               existing_type=sa.NUMERIC(precision=12, scale=2),
               nullable=False)
    op.alter_column('notifications', 'alert_cycle',
               existing_type=sa.INTEGER(),
               nullable=False)
    op.alter_column('notifications', 'offer_id',
               existing_type=sa.INTEGER(),
               nullable=False)
    op.alter_column('notifications', 'watch_id',
               existing_type=sa.INTEGER(),
               nullable=False)
    op.drop_column('notifications', 'payload')
    op.drop_column('notifications', 'verification_id')
    op.drop_column('notifications', 'kind')
    op.drop_table('email_verifications')

"""add price_history and change counters (v0.6, D1, D4, D5, D13)

Revision ID: b1e6c0a3d5f7
Revises: 4c266716ff92
Create Date: 2026-12-02 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b1e6c0a3d5f7'
down_revision: Union[str, Sequence[str], None] = '4c266716ff92'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('price_history',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('offer_id', sa.Integer(), nullable=False),
    sa.Column('observed_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('price', sa.Numeric(12, 2), nullable=False),
    sa.Column('currency', sa.String(3), nullable=False),
    sa.Column('in_stock', sa.Boolean(), nullable=False),
    sa.CheckConstraint('price > 0', name='ck_price_history_price_positive'),
    sa.CheckConstraint("currency ~ '^[A-Z]{3}$'", name='ck_price_history_currency_format'),
    sa.ForeignKeyConstraint(['offer_id'], ['offers.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('offer_id', 'observed_at', name='uq_price_history_offer_observed'),
    )
    op.add_column('source_runs', sa.Column('price_changes', sa.Integer(), nullable=True))
    op.add_column('source_runs', sa.Column('availability_changes', sa.Integer(), nullable=True))
    # D4/D13: punto inicial por oferta existente con su estado actual.
    op.execute(
        "INSERT INTO price_history (offer_id, observed_at, price, currency, in_stock) "
        "SELECT id, last_checked_at, current_price, currency, in_stock FROM offers"
    )


def downgrade() -> None:
    op.drop_column('source_runs', 'availability_changes')
    op.drop_column('source_runs', 'price_changes')
    op.drop_table('price_history')

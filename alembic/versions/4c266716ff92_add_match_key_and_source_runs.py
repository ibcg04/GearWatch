"""add match_key and source_runs

Revision ID: 4c266716ff92
Revises: a709bd8bf784
Create Date: 2026-12-01 16:53:44.320138

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4c266716ff92'
down_revision: Union[str, Sequence[str], None] = 'a709bd8bf784'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('source_runs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('store_id', sa.Integer(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('error_type', sa.Text(), nullable=True),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('received', sa.Integer(), nullable=True),
    sa.Column('created', sa.Integer(), nullable=True),
    sa.Column('updated', sa.Integer(), nullable=True),
    sa.CheckConstraint("status IN ('running', 'ok', 'error')", name='ck_source_runs_status'),
    sa.ForeignKeyConstraint(['store_id'], ['stores.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.add_column('products', sa.Column('match_key', sa.Text(), nullable=True))
    op.add_column('products', sa.Column('match_locked', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.create_index('uq_products_match_key', 'products', ['match_key'], unique=True, postgresql_where=sa.text('match_key IS NOT NULL'))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('uq_products_match_key', table_name='products', postgresql_where=sa.text('match_key IS NOT NULL'))
    op.drop_column('products', 'match_locked')
    op.drop_column('products', 'match_key')
    op.drop_table('source_runs')

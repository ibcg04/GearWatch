"""accesorios subcategories

Revision ID: 7645e92adbc3
Revises: ef88e0e848a9
Create Date: 2026-12-02 13:46:31.848286

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7645e92adbc3'
down_revision: Union[str, Sequence[str], None] = 'ef88e0e848a9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """v1.5: subcategoría de accesorios; «cables» deja de ser categoría principal.

    Los demás accesorios quedan en «otros» hasta `python -m app.reclassify --force`.
    """
    op.add_column("products", sa.Column("subcategory", sa.Text(), nullable=True))
    op.execute("UPDATE products SET category = 'accesorios', subcategory = 'cables' "
               "WHERE category = 'cables'")
    op.execute("UPDATE products SET subcategory = 'otros' "
               "WHERE category = 'accesorios' AND subcategory IS NULL")


def downgrade() -> None:
    op.execute("UPDATE products SET category = 'cables' WHERE subcategory = 'cables'")
    op.drop_column("products", "subcategory")

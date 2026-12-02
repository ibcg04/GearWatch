"""rename correas category to accesorios

Revision ID: 1650a6478b6e
Revises: fbbdec429ff9
Create Date: 2026-12-02 12:32:24.122344

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1650a6478b6e'
down_revision: Union[str, Sequence[str], None] = 'fbbdec429ff9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """v1.3: la categoría «correas» pasa a «accesorios» (datos, sin cambio de esquema)."""
    op.execute("UPDATE products SET category = 'accesorios' WHERE category = 'correas'")


def downgrade() -> None:
    """Solo vuelven las correas; soportes, afinadores y capos quedan sin categoría."""
    op.execute("UPDATE products SET category = NULL WHERE category = 'accesorios'")
    op.execute(
        "UPDATE products p SET category = 'correas' WHERE p.category IS NULL AND EXISTS ("
        "SELECT 1 FROM offers o "
        "WHERE o.product_id = p.id AND o.original_name ~* '(correa|strap)')"
    )

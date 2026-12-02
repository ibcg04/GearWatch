"""merge forros into accesorios

Revision ID: ef88e0e848a9
Revises: 1650a6478b6e
Create Date: 2026-12-02 12:38:14.521804

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ef88e0e848a9'
down_revision: Union[str, Sequence[str], None] = '1650a6478b6e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """v1.3: «forros» (fundas, estuches, gig bags) pasa a «accesorios»."""
    op.execute("UPDATE products SET category = 'accesorios' WHERE category = 'forros'")


def downgrade() -> None:
    """Vuelven a «forros» los accesorios cuyas ofertas son fundas o estuches."""
    op.execute(
        "UPDATE products p SET category = 'forros' WHERE p.category = 'accesorios' AND EXISTS ("
        "SELECT 1 FROM offers o WHERE o.product_id = p.id "
        "AND o.original_name ~* '(forro|funda|estuche|gig ?bag|case|bolso|maleta)')"
    )

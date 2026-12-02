"""Rellena `products.category` de productos existentes (v1.2, D9, D11, D14).

Uso: python -m app.reclassify [--dry-run] [--force]

Por defecto solo escribe productos con `category IS NULL`; `--force` recalcula todos
(para aplicar correcciones del clasificador). La clase sale de la oferta publicada de
menor id (si no hay, la no publicada de menor id). Si las ofertas del producto dan clases
distintas, no se escribe y se cuenta como conflicto. Todo en una transacción.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.ingest import ADVISORY_LOCK_KEY
from app.models import Offer, Product
from app.taxonomy import classify_full


@dataclass
class ReclassifyReport:
    filled: int = 0
    unclassified: int = 0
    conflicts: int = 0


def reclassify(engine: Engine, dry_run: bool = False, force: bool = False) -> ReclassifyReport:
    report = ReclassifyReport()
    with Session(engine) as session, session.begin():
        session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": ADVISORY_LOCK_KEY})
        products = session.execute(
            select(Product).where(True if force else Product.category.is_(None))
            .order_by(Product.id)
        ).scalars().all()
        for product in products:
            offers = session.execute(
                select(Offer).where(Offer.product_id == product.id)
                .order_by(Offer.is_listed.desc(), Offer.id.asc())
            ).scalars().all()
            pairs = [classify_full(o.original_name, o.source_categories) for o in offers]
            found = {c for c, _ in pairs if c is not None}
            if len(found) > 1:
                report.conflicts += 1
            elif not pairs or pairs[0][0] is None:
                report.unclassified += 1
            elif (product.category, product.subcategory) != pairs[0]:
                product.category, product.subcategory = pairs[0]
                report.filled += 1
        if dry_run:
            session.rollback()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rellena la categoría propia de los productos.")
    parser.add_argument("--dry-run", action="store_true", help="calcula sin escribir")
    parser.add_argument("--force", action="store_true",
                        help="recalcula también productos que ya tienen categoría")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    from app.db import make_engine

    engine = make_engine()
    try:
        r = reclassify(engine, dry_run=args.dry_run, force=args.force)
    finally:
        engine.dispose()
    prefix = "[dry-run] " if args.dry_run else ""
    print(f"{prefix}filled={r.filled} unclassified={r.unclassified} conflicts={r.conflicts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

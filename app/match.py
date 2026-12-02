"""Completa claves de coincidencia y fusiona productos equivalentes (v0.5, D9).

Uso: python -m app.match [--dry-run]

Una sola transacción, con el lock global de la ingesta como primera sentencia.
Nunca reescribe una clave existente ni toca productos con `match_locked`.
Un grupo cuya fusión dejaría dos ofertas de la misma tienda en un producto se
rechaza entero y se informa para revisión manual.
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import delete, select, text, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import ConfigError
from app.ingest import ADVISORY_LOCK_KEY
from app.models import Offer, Product
from app.normalize import normalize


@dataclass
class Merge:
    match_key: str
    target_id: int
    absorbed_ids: list[int]


@dataclass
class Conflict:
    match_key: str
    product_ids: list[int]
    duplicated_store_ids: list[int]


@dataclass
class MatchReport:
    filled: int = 0
    merges: list[Merge] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    deleted: int = 0


def _run(session: Session) -> MatchReport:
    report = MatchReport()
    # D9: el lock es la primera sentencia de la transacción.
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": ADVISORY_LOCK_KEY})

    candidates = session.execute(
        select(Product)
        .where(Product.match_key.is_(None), Product.match_locked.is_(False))
        .order_by(Product.id)
    ).scalars().all()

    by_key: dict[str, list[Product]] = defaultdict(list)
    for product in candidates:
        norm = normalize(product.name)
        if norm.match_key is None:
            continue
        by_key[norm.match_key].append(product)

    for key in sorted(by_key):
        members = by_key[key]
        existing = session.execute(
            select(Product).where(Product.match_key == key)
        ).scalar_one_or_none()
        group = ([existing] if existing is not None else []) + members
        target = existing if existing is not None else members[0]

        if len(group) > 1:
            ids = [p.id for p in group]
            rows = session.execute(
                select(Offer.product_id, Offer.store_id).where(Offer.product_id.in_(ids))
            ).all()
            per_store: dict[int, int] = defaultdict(int)
            for _, store_id in rows:
                per_store[store_id] += 1
            dup = sorted(s for s, n in per_store.items() if n > 1)
            if dup:
                report.conflicts.append(Conflict(key, sorted(ids), dup))
                continue
            absorbed = sorted(p.id for p in group if p.id != target.id)
            session.execute(
                update(Offer).where(Offer.product_id.in_(absorbed)).values(product_id=target.id)
            )
            session.execute(delete(Product).where(Product.id.in_(absorbed)))
            report.merges.append(Merge(key, target.id, absorbed))
            report.deleted += len(absorbed)

        if target.match_key is None:
            norm = normalize(target.name)
            target.brand, target.model, target.match_key = norm.brand, norm.model, key
            report.filled += 1
        session.flush()
    return report


def match_products(engine: Engine, dry_run: bool = False) -> MatchReport:
    session = Session(engine)
    try:
        report = _run(session)
        if dry_run:
            session.rollback()
        else:
            session.commit()
        return report
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Completa claves y fusiona productos equivalentes.")
    parser.add_argument("--dry-run", action="store_true", help="muestra los cambios sin escribir")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        from app.db import make_engine

        engine = make_engine()
        try:
            report = match_products(engine, dry_run=args.dry_run)
        finally:
            engine.dispose()
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"Error de base de datos: {type(exc).__name__}", file=sys.stderr)
        return 1
    prefix = "[dry-run] " if args.dry_run else ""
    for m in report.merges:
        print(f"{prefix}MERGE {m.match_key}: producto #{m.target_id} absorbe {m.absorbed_ids}")
    for c in report.conflicts:
        print(f"{prefix}CONFLICT {c.match_key}: productos {c.product_ids}, "
              f"tiendas con más de una oferta {c.duplicated_store_ids} (revisión manual)")
    print(f"{prefix}claves asignadas={report.filled} fusiones={len(report.merges)} "
          f"conflictos={len(report.conflicts)} productos eliminados={report.deleted}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

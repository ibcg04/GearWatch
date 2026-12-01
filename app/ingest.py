"""Ingesta idempotente de un export del scraper a PostgreSQL (v0.3).

Uso: python -m app.ingest data/products_<ts>.json
"""
from __future__ import annotations

import json
import logging
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import ConfigError
from app.models import Offer, Product, Store

logger = logging.getLogger("gearwatch.ingest")

STORE_SLUG = "importmusic-ec"
STORE_NAME = "Import Music"
STORE_URL = "https://importmusic.ec"
ADVISORY_LOCK_KEY = 0x6765617277617463  # "gearwatc"
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_MAX_PRICE = Decimal(10) ** 10


class IngestError(ValueError):
    """Entrada inválida: la ingesta aborta sin tocar la base."""


@dataclass(frozen=True)
class OfferData:
    external_id: str
    name: str
    price: Decimal
    currency: str
    url: str
    in_stock: bool
    categories: list[str]


@dataclass(frozen=True)
class Export:
    scraped_at: datetime
    offers: list[OfferData]


@dataclass
class IngestReport:
    created: int = 0
    updated: int = 0
    refreshed: int = 0
    unchanged: int = 0
    stale: int = 0


def _parse_offer(raw: Any, index: int) -> OfferData:
    def bad(msg: str) -> IngestError:
        return IngestError(f"producto #{index}: {msg}")

    if not isinstance(raw, dict):
        raise bad("no es un objeto")
    pid = raw.get("id")
    if isinstance(pid, bool) or not isinstance(pid, int):
        raise bad(f"id inválido: {pid!r}")
    name, url = raw.get("name"), raw.get("url")
    if not isinstance(name, str) or not name.strip():
        raise bad("name inválido")
    if not isinstance(url, str) or not url.strip():
        raise bad("url inválida")
    try:
        price = Decimal(str(raw.get("price")))
    except InvalidOperation:
        raise bad(f"precio inválido: {raw.get('price')!r}") from None
    if not price.is_finite() or price <= 0 or price >= _MAX_PRICE:
        raise bad(f"precio fuera de rango: {price}")
    if price.as_tuple().exponent < -2:
        raise bad(f"precio con más de 2 decimales: {price}")
    currency = raw.get("currency")
    if not isinstance(currency, str) or not _CURRENCY_RE.match(currency):
        raise bad(f"moneda inválida: {currency!r}")
    in_stock = raw.get("in_stock")
    if not isinstance(in_stock, bool):
        raise bad("in_stock debe ser booleano")
    cats = raw.get("categories", [])
    if not isinstance(cats, list) or not all(isinstance(c, str) for c in cats):
        raise bad("categories debe ser una lista de textos")
    return OfferData(
        str(pid), name, price.quantize(Decimal("0.01")), currency, url, in_stock, list(cats)
    )


def parse_export(data: Any) -> Export:
    if not isinstance(data, dict):
        raise IngestError("el JSON raíz debe ser un objeto")
    raw_ts = data.get("scraped_at")
    if not isinstance(raw_ts, str):
        raise IngestError("falta scraped_at")
    try:
        scraped_at = datetime.fromisoformat(raw_ts)
    except ValueError:
        raise IngestError(f"scraped_at inválido: {raw_ts!r}") from None
    if scraped_at.tzinfo is None:
        raise IngestError("scraped_at debe incluir zona horaria")
    products = data.get("products")
    if not isinstance(products, list):
        raise IngestError("falta products")
    offers = [_parse_offer(p, i) for i, p in enumerate(products)]
    ids = [o.external_id for o in offers]
    if len(set(ids)) != len(ids):
        raise IngestError("hay ids de producto duplicados")
    return Export(scraped_at, offers)


def load_export(path: Path) -> Export:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise IngestError(f"no se puede leer {path}: {exc.strerror or exc}") from None
    except ValueError as exc:
        raise IngestError(f"{path} no es JSON válido: {exc}") from None
    return parse_export(data)


def _get_or_create_store(session: Session) -> Store:
    session.execute(
        pg_insert(Store)
        .values(slug=STORE_SLUG, name=STORE_NAME, website_url=STORE_URL)
        .on_conflict_do_nothing(index_elements=["slug"])
    )
    return session.execute(select(Store).where(Store.slug == STORE_SLUG)).scalar_one()


# (atributo de Offer, atributo de OfferData)
_FIELDS = (
    ("original_name", "name"),
    ("current_price", "price"),
    ("currency", "currency"),
    ("product_url", "url"),
    ("in_stock", "in_stock"),
    ("source_categories", "categories"),
)


def ingest(engine: Engine, export: Export) -> IngestReport:
    report = IngestReport()
    with Session(engine) as session, session.begin():
        # D9: el lock debe ser la primera sentencia de la transacción.
        session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": ADVISORY_LOCK_KEY})
        store = _get_or_create_store(session)
        ids = [o.external_id for o in export.offers]
        existing = {
            o.external_id: o
            for o in session.execute(
                select(Offer).where(Offer.store_id == store.id, Offer.external_id.in_(ids))
            ).scalars()
        }
        for data in export.offers:
            offer = existing.get(data.external_id)
            if offer is None:
                session.add(
                    Offer(
                        product=Product(name=data.name),
                        store=store,
                        external_id=data.external_id,
                        original_name=data.name,
                        current_price=data.price,
                        currency=data.currency,
                        product_url=data.url,
                        in_stock=data.in_stock,
                        source_categories=data.categories,
                        first_seen_at=export.scraped_at,
                        last_checked_at=export.scraped_at,
                    )
                )
                report.created += 1
            elif export.scraped_at == offer.last_checked_at:
                report.unchanged += 1
            elif export.scraped_at < offer.last_checked_at:
                report.stale += 1
            else:
                changed = False
                for attr, key in _FIELDS:
                    new = getattr(data, key)
                    if getattr(offer, attr) != new:
                        setattr(offer, attr, new)
                        changed = True
                offer.last_checked_at = export.scraped_at
                if changed:
                    report.updated += 1
                else:
                    report.refreshed += 1
    logger.info("Ingesta: %s", report)
    return report


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("Uso: python -m app.ingest <archivo.json>", file=sys.stderr)
        return 2
    try:
        export = load_export(Path(args[0]))
        from app.db import make_engine

        engine = make_engine()
        try:
            report = ingest(engine, export)
        finally:
            engine.dispose()
    except (IngestError, ConfigError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        first = str(exc).splitlines()[0] if str(exc) else ""
        print(f"Error de base de datos: {type(exc).__name__}: {first}", file=sys.stderr)
        return 1
    print(
        f"created={report.created} updated={report.updated} refreshed={report.refreshed} "
        f"unchanged={report.unchanged} stale={report.stale}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Ingesta idempotente de un export del scraper a PostgreSQL (v0.3).

Uso: python -m app.ingest data/products_<ts>.json
"""
from __future__ import annotations

import json
import logging
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import ConfigError
from app.models import Offer, PriceHistory, Product, Store
from app.normalize import normalize
from app.sources import SourceConfig, UnknownSource, get_source, source_for_url

logger = logging.getLogger("gearwatch.ingest")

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
    image_url: str | None = None  # v1.1
    category: str | None = None  # v1.2: clase propia (app.taxonomy)
    subcategory: str | None = None  # v1.5: subcategoría de accesorios


@dataclass(frozen=True)
class Export:
    scraped_at: datetime
    offers: list[OfferData]
    store: str | None = None  # slug de la tienda (exports de v0.5 en adelante)
    source: str | None = None  # URL de la API (todos los exports)
    # v1.0 D16: metadatos de completitud; None en exports antiguos (nunca deslistan).
    expected: int | None = None
    received: int | None = None
    discarded: int | None = None
    # Ids de los descartados (p. ej. precio 0): siguen publicados en la tienda.
    # None si algún descarte no trae id: entonces no se sabe qué faltó.
    discarded_ids: frozenset[str] | None = None
    # v1.2 D10: ids que el clasificador rechazó; NO cuentan como vistos.
    out_of_catalog: frozenset[str] = frozenset()

    @property
    def is_complete(self) -> bool:
        """v1.0 D16: todas las páginas llegaron y cada elemento recibido es identificable."""
        return (self.expected is not None and self.received == self.expected
                and self.discarded is not None and self.discarded_ids is not None
                and len(self.offers) + self.discarded + len(self.out_of_catalog)
                == self.expected)


@dataclass
class IngestReport:
    created: int = 0
    updated: int = 0
    refreshed: int = 0
    unchanged: int = 0
    stale: int = 0
    unmatched_same_store: int = 0  # D8: oferta que no se unió porque su tienda ya estaba en el producto
    price_changes: int = 0  # v0.6 D5: cambió precio o moneda
    availability_changes: int = 0  # v0.6 D5: cambió in_stock
    delisted: int = 0  # v1.0 D2: ofertas que dejaron de publicarse
    relisted: int = 0
    delist_skipped_reason: str | None = field(default=None, compare=False)  # diagnóstico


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
    image = raw.get("image_url")
    if image is not None and (not isinstance(image, str) or not image.startswith("https://")
                              or len(image) > 2000):
        raise bad("image_url debe ser una URL https")
    category = raw.get("category")
    if category is not None:
        from app.taxonomy import CATEGORIES

        if category not in CATEGORIES:
            raise bad(f"category desconocida: {category!r}")
    subcategory = raw.get("subcategory")
    if subcategory is not None:
        from app.taxonomy import SUBCATEGORIES

        if subcategory not in SUBCATEGORIES or category != "accesorios":
            raise bad(f"subcategory inválida: {subcategory!r}")
    return OfferData(
        str(pid), name, price.quantize(Decimal("0.01")), currency, url, in_stock, list(cats), image,
        category, subcategory,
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
    store, source = data.get("store"), data.get("source")
    for field, value in (("store", store), ("source", source)):
        if value is not None and not isinstance(value, str):
            raise IngestError(f"{field} debe ser un texto")
    def count(name: str, value: Any) -> int | None:
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise IngestError(f"{name} debe ser un entero >= 0")
        return value

    discarded = data.get("discarded")
    if discarded is not None and not isinstance(discarded, list):
        raise IngestError("discarded debe ser una lista")
    discarded_ids: frozenset[str] | None = None
    if discarded is not None:
        raw_ids = [d.get("id") if isinstance(d, dict) else None for d in discarded]
        if all(isinstance(i, int) and not isinstance(i, bool) for i in raw_ids):
            discarded_ids = frozenset(str(i) for i in raw_ids)
    return Export(
        scraped_at, offers, store, source,
        expected=count("expected_total", data.get("expected_total")),
        received=count("received", data.get("received")),
        discarded=None if discarded is None else len(discarded),
        discarded_ids=discarded_ids,
        out_of_catalog=_out_of_catalog(data.get("out_of_catalog")),
    )


def _out_of_catalog(value: Any) -> frozenset[str]:
    if value is None:
        return frozenset()
    if not isinstance(value, list) or not all(
            isinstance(i, int) and not isinstance(i, bool) for i in value):
        raise IngestError("out_of_catalog debe ser una lista de ids enteros")
    return frozenset(str(i) for i in value)


def resolve_source(export: Export) -> SourceConfig:
    """D3: determina la tienda de un export y comprueba que sea consistente."""
    try:
        if export.store is not None:
            config = get_source(export.store)
            if export.source is not None and export.source != config.api_url:
                raise IngestError(
                    f"el export dice store={export.store!r} pero su source no coincide con esa tienda"
                )
            return config
        if export.source is not None:
            return source_for_url(export.source)
    except UnknownSource as exc:
        raise IngestError(str(exc)) from None
    raise IngestError("el export no indica la tienda (faltan store y source)")


def load_export(path: Path) -> Export:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise IngestError(f"no se puede leer {path}: {exc.strerror or exc}") from None
    except ValueError as exc:
        raise IngestError(f"{path} no es JSON válido: {exc}") from None
    return parse_export(data)


def _get_or_create_store(session: Session, source: SourceConfig) -> Store:
    session.execute(
        pg_insert(Store)
        .values(slug=source.slug, name=source.name, website_url=source.website_url)
        .on_conflict_do_nothing(index_elements=["slug"])
    )
    return session.execute(select(Store).where(Store.slug == source.slug)).scalar_one()


def _product_for_new_offer(
    session: Session, store: Store, data: OfferData, report: IngestReport
) -> Product:
    """D8: producto de una oferta nueva. Une por match_key solo si la tienda no está ya en él."""
    norm = normalize(data.name)
    if norm.match_key is None:
        product = Product(name=data.name, brand=norm.brand, model=norm.model,
                          image_url=data.image_url, category=data.category,
                          subcategory=data.subcategory)
        session.add(product)
        return product
    # El predicado WHERE es obligatorio para que PostgreSQL infiera el índice parcial.
    session.execute(
        pg_insert(Product)
        .values(name=data.name, brand=norm.brand, model=norm.model, match_key=norm.match_key,
                image_url=data.image_url, category=data.category,
                          subcategory=data.subcategory)
        .on_conflict_do_nothing(
            index_elements=[Product.match_key], index_where=Product.match_key.isnot(None)
        )
    )
    product = session.execute(
        select(Product).where(Product.match_key == norm.match_key)
    ).scalar_one()
    same_store = session.execute(
        select(Offer.id).where(Offer.product_id == product.id, Offer.store_id == store.id).limit(1)
    ).first()
    if same_store is None:
        return product
    # La tienda ya tiene una oferta en ese producto: no se une y se bloquea el producto nuevo.
    report.unmatched_same_store += 1
    lone = Product(name=data.name, brand=norm.brand, model=norm.model, match_locked=True,
                   image_url=data.image_url, category=data.category, subcategory=data.subcategory)
    session.add(lone)
    return lone


# (atributo de Offer, atributo de OfferData)
_FIELDS = (
    ("original_name", "name"),
    ("current_price", "price"),
    ("currency", "currency"),
    ("product_url", "url"),
    ("in_stock", "in_stock"),
    ("source_categories", "categories"),
    ("image_url", "image_url"),
)


def _history_point(offer: Offer, observed_at: datetime) -> PriceHistory:
    return PriceHistory(
        offer=offer, observed_at=observed_at, price=offer.current_price,
        currency=offer.currency, in_stock=offer.in_stock,
    )


def ingest(engine: Engine, export: Export, source: SourceConfig | None = None) -> IngestReport:
    source = source or resolve_source(export)
    report = IngestReport()
    with Session(engine) as session, session.begin():
        # D9: el lock debe ser la primera sentencia de la transacción.
        session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": ADVISORY_LOCK_KEY})
        store = _get_or_create_store(session, source)
        ids = [o.external_id for o in export.offers]
        # v1.0 D10: denominador antes de aplicar el export, dentro de la transacción.
        listed_before = session.execute(
            select(func.count(Offer.id)).where(Offer.store_id == store.id, Offer.is_listed.is_(True))
        ).scalar_one()
        existing = {
            o.external_id: o
            for o in session.execute(
                select(Offer).where(Offer.store_id == store.id, Offer.external_id.in_(ids))
            ).scalars()
        }
        for data in export.offers:
            offer = existing.get(data.external_id)
            if offer is None:
                offer = Offer(
                    product=_product_for_new_offer(session, store, data, report),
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
                    last_seen_at=export.scraped_at,
                    image_url=data.image_url,
                    )
                session.add(offer)
                session.add(_history_point(offer, export.scraped_at))  # v0.6 D2: punto inicial
                report.created += 1
            elif export.scraped_at == offer.last_checked_at:
                report.unchanged += 1
            elif export.scraped_at < offer.last_checked_at:
                report.stale += 1
            else:
                # v0.6 D17: estado anterior antes de aplicar el export.
                before = (offer.current_price, offer.currency, offer.in_stock)
                changed = False
                for attr, key in _FIELDS:
                    new = getattr(data, key)
                    if getattr(offer, attr) != new:
                        setattr(offer, attr, new)
                        changed = True
                offer.last_checked_at = export.scraped_at
                # v1.1: un producto sin imagen toma la primera que aparezca en sus ofertas.
                if data.image_url and offer.product.image_url is None:
                    offer.product.image_url = data.image_url
                # v1.2 D11: la clase se fija una vez; solo se rellena si falta.
                if data.category and offer.product.category is None:
                    offer.product.category = data.category
                    offer.product.subcategory = data.subcategory
                offer.last_seen_at = export.scraped_at
                if not offer.is_listed:  # D2: reaparece
                    offer.is_listed = True
                    report.relisted += 1
                price_changed = before[:2] != (offer.current_price, offer.currency)
                stock_changed = before[2] != offer.in_stock
                if price_changed or stock_changed:
                    session.add(_history_point(offer, export.scraped_at))
                    report.price_changes += price_changed
                    report.availability_changes += stock_changed
                if changed:
                    report.updated += 1
                else:
                    report.refreshed += 1
        seen = set(ids) | set(export.discarded_ids or ())
        _delist_missing(session, store, export, seen, listed_before, report)
    logger.info("Ingesta: %s", report)
    return report


DELIST_MIN_RATIO = 0.5


def _delist_missing(session: Session, store: Store, export: Export, seen: set[str],
                    listed_before: int, report: IngestReport) -> None:
    """v1.0 D2/D9/D10: deslista lo no recibido solo tras una corrida completa y nueva."""
    if not export.is_complete:
        report.delist_skipped_reason = "corrida incompleta"
        return
    if store.last_full_scan_at is not None and export.scraped_at <= store.last_full_scan_at:
        report.delist_skipped_reason = "export no posterior a la última corrida completa"
        return
    if len(export.offers) < DELIST_MIN_RATIO * listed_before:
        report.delist_skipped_reason = (
            f"recibidas {len(export.offers)} < {DELIST_MIN_RATIO:.0%} de {listed_before} listadas")
        logger.warning("%s: no se deslista: %s", store.slug, report.delist_skipped_reason)
        return
    missing = session.execute(
        select(Offer).where(
            Offer.store_id == store.id, Offer.is_listed.is_(True),
            Offer.external_id.notin_(seen or {""}),
            (Offer.last_seen_at < export.scraped_at) | Offer.last_seen_at.is_(None),
        )
    ).scalars().all()
    for offer in missing:
        offer.is_listed = False
        if offer.in_stock:
            offer.in_stock = False
            session.add(_history_point(offer, export.scraped_at))
            report.availability_changes += 1
        report.delisted += 1
    store.last_full_scan_at = export.scraped_at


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
    except (IngestError, ConfigError, UnknownSource) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        first = str(exc).splitlines()[0] if str(exc) else ""
        print(f"Error de base de datos: {type(exc).__name__}: {first}", file=sys.stderr)
        return 1
    print(
        f"created={report.created} updated={report.updated} refreshed={report.refreshed} "
        f"unchanged={report.unchanged} stale={report.stale} "
        f"unmatched_same_store={report.unmatched_same_store} "
        f"price_changes={report.price_changes} "
        f"availability_changes={report.availability_changes}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

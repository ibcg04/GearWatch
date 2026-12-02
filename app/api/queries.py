"""Consultas compartidas: patrón de `q` (D7b) y `best_offer` (D11)."""
from sqlalchemy import and_, func, select
from sqlalchemy.sql import Select

from app.models import Offer, Product, Store


def like_pattern(q: str) -> str:
    """Escapa `\\`, luego `%` y `_`, y envuelve en %...% (se pasa como parámetro)."""
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def best_offer_subquery():
    """Una fila por producto: moneda de la oferta de menor id, luego
    in_stock DESC, current_price ASC, id ASC (D11)."""
    first_currency = (
        select(Offer.product_id, Offer.currency)
        .where(Offer.is_listed.is_(True))  # v1.0 D13
        .distinct(Offer.product_id)
        .order_by(Offer.product_id, Offer.id)
        .subquery("first_currency")
    )
    return (
        select(
            Offer.id.label("offer_id"),
            Offer.product_id,
            Offer.store_id,
            Offer.current_price,
            Offer.currency,
            Offer.in_stock,
        )
        .join(
            first_currency,
            and_(
                first_currency.c.product_id == Offer.product_id,
                first_currency.c.currency == Offer.currency,
            ),
        )
        .where(Offer.is_listed.is_(True))
        .distinct(Offer.product_id)
        .order_by(
            Offer.product_id, Offer.in_stock.desc(), Offer.current_price.asc(), Offer.id.asc()
        )
        .subquery("best")
    )


def offer_counts_subquery():
    """Una fila por producto: todas sus ofertas y las tiendas distintas (D11 de v0.5)."""
    return (
        select(
            Offer.product_id,
            func.count(Offer.id).label("offers_count"),
            func.count(func.distinct(Offer.store_id)).label("stores_count"),
        )
        .where(Offer.is_listed.is_(True))  # v1.0 D13: solo ofertas publicadas
        .group_by(Offer.product_id)
        .subquery("counts")
    )


def with_best_offer(stmt: Select, best, counts) -> Select:
    return (
        stmt.select_from(Product)
        .outerjoin(best, best.c.product_id == Product.id)
        .outerjoin(Store, Store.id == best.c.store_id)
        .outerjoin(counts, counts.c.product_id == Product.id)
    )

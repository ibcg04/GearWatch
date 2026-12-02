"""Historial de precios, estadísticas y cambios recientes (v0.6, D6, D7, D14, D15)."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_session
from app.api.routers.offers import Limit, OffsetQ
from app.api.schemas import (
    ErrorOut, HistoryPoint, OfferSeries, Page, PriceChange, PriceStats, ProductHistoryOut,
    ProductPriceStats, StoreRef,
)
from app.models import Offer, PriceHistory, Product, Store

router = APIRouter(tags=["history"])

_ERRORS = {404: {"model": ErrorOut}, 503: {"model": ErrorOut}}
DEFAULT_WINDOW = timedelta(days=7)


@router.get("/offers/{offer_id}/history", response_model=Page[HistoryPoint], responses=_ERRORS)
def offer_history(
    offer_id: int, limit: Limit = 20, offset: OffsetQ = 0, session: Session = Depends(get_session)
):
    if session.execute(select(Offer.id).where(Offer.id == offer_id)).first() is None:
        raise HTTPException(status_code=404, detail="oferta no encontrada")
    cond = PriceHistory.offer_id == offer_id
    total = session.execute(select(func.count(PriceHistory.id)).where(cond)).scalar_one()
    rows = session.execute(
        select(PriceHistory).where(cond)
        .order_by(PriceHistory.observed_at.asc(), PriceHistory.id.asc())
        .limit(limit).offset(offset)
    ).scalars()
    items = [HistoryPoint(observed_at=h.observed_at, price=h.price, currency=h.currency,
                          in_stock=h.in_stock) for h in rows]
    return Page[HistoryPoint](items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/products/{product_id}/price-stats", response_model=ProductPriceStats, responses=_ERRORS
)
def product_price_stats(product_id: int, session: Session = Depends(get_session)):
    """D6: se calcula al consultar; una entrada por moneda; desempate observed_at, id (D17)."""
    if session.execute(select(Product.id).where(Product.id == product_id)).first() is None:
        raise HTTPException(status_code=404, detail="producto no encontrado")
    points = session.execute(
        select(PriceHistory).join(Offer, Offer.id == PriceHistory.offer_id)
        .where(Offer.product_id == product_id)
        .order_by(PriceHistory.observed_at.asc(), PriceHistory.id.asc())
    ).scalars().all()
    by_currency: dict[str, list[PriceHistory]] = {}
    for p in points:
        by_currency.setdefault(p.currency, []).append(p)
    stats = []
    for currency in sorted(by_currency):
        pts = by_currency[currency]
        # Comparación estricta sobre la lista ordenada: el primero en aparecer gana el empate.
        lo = hi = pts[0]
        for p in pts[1:]:
            if p.price < lo.price:
                lo = p
            if p.price > hi.price:
                hi = p
        stats.append(PriceStats(
            currency=currency, min_price=lo.price, min_at=lo.observed_at,
            max_price=hi.price, max_at=hi.observed_at,
            first_price=pts[0].price, first_at=pts[0].observed_at,
            last_price=pts[-1].price, last_at=pts[-1].observed_at, points=len(pts),
        ))
    return ProductPriceStats(product_id=product_id, stats=stats)


def _kind(price, prev_price, currency, prev_currency, stock, prev_stock) -> str:
    if currency != prev_currency:
        return "currency"
    p, s = price != prev_price, stock != prev_stock
    return "both" if p and s else ("price" if p else "availability")


@router.get("/price-changes", response_model=Page[PriceChange], responses={503: {"model": ErrorOut}})
def price_changes(
    since: datetime | None = None,
    limit: Limit = 20,
    offset: OffsetQ = 0,
    session: Session = Depends(get_session),
):
    """D15: lag() por oferta; el primer punto no es un cambio."""
    if since is None:
        since = datetime.now(timezone.utc) - DEFAULT_WINDOW
    elif since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    window = dict(partition_by=PriceHistory.offer_id,
                  order_by=(PriceHistory.observed_at, PriceHistory.id))
    lagged = select(
        PriceHistory.id, PriceHistory.offer_id, PriceHistory.observed_at,
        PriceHistory.price, PriceHistory.currency, PriceHistory.in_stock,
        func.lag(PriceHistory.price).over(**window).label("prev_price"),
        func.lag(PriceHistory.currency).over(**window).label("prev_currency"),
        func.lag(PriceHistory.in_stock).over(**window).label("prev_stock"),
    ).subquery()
    conds = (lagged.c.prev_price.isnot(None), lagged.c.observed_at >= since)
    total = session.execute(select(func.count()).select_from(lagged).where(*conds)).scalar_one()
    rows = session.execute(
        select(lagged, Offer.product_id, Store.slug)
        .join(Offer, Offer.id == lagged.c.offer_id)
        .join(Store, Store.id == Offer.store_id)
        .where(*conds)
        .order_by(lagged.c.observed_at.desc(), lagged.c.id.desc())
        .limit(limit).offset(offset)
    ).all()
    items = [
        PriceChange(
            offer_id=r.offer_id, product_id=r.product_id, store_slug=r.slug,
            observed_at=r.observed_at, currency=r.currency, price=r.price,
            previous_price=r.prev_price, in_stock=r.in_stock, previous_in_stock=r.prev_stock,
            kind=_kind(r.price, r.prev_price, r.currency, r.prev_currency, r.in_stock, r.prev_stock),
        )
        for r in rows
    ]
    return Page[PriceChange](items=items, total=total, limit=limit, offset=offset)


MAX_POINTS_PER_OFFER = 1000


@router.get("/products/{product_id}/history", response_model=ProductHistoryOut, responses=_ERRORS)
def product_history(product_id: int, session: Session = Depends(get_session)):
    """v0.7 D13: series por oferta en la moneda base de /comparison (la de menor id)."""
    if session.execute(select(Product.id).where(Product.id == product_id)).first() is None:
        raise HTTPException(status_code=404, detail="producto no encontrado")
    offers = session.execute(
        select(Offer).where(Offer.product_id == product_id)
        .options(joinedload(Offer.store)).order_by(Offer.id)
    ).scalars().all()
    if not offers:
        return ProductHistoryOut(product_id=product_id, currency=None, series=[])
    listed = [o for o in offers if o.is_listed]
    base = (listed or offers)[0].currency  # v1.0 D13: misma moneda base que /comparison
    series = []
    for o in (o for o in offers if o.currency == base):
        recent = session.execute(
            select(PriceHistory)
            .where(PriceHistory.offer_id == o.id, PriceHistory.currency == base)
            .order_by(PriceHistory.observed_at.desc(), PriceHistory.id.desc())
            .limit(MAX_POINTS_PER_OFFER)
        ).scalars().all()
        series.append(OfferSeries(
            offer_id=o.id, store=StoreRef.model_validate(o.store),
            points=[HistoryPoint(observed_at=h.observed_at, price=h.price, currency=h.currency,
                                 in_stock=h.in_stock) for h in reversed(recent)],
        ))
    return ProductHistoryOut(product_id=product_id, currency=base, series=series)

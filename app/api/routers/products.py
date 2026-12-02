from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import any_, exists, func, literal, select
from sqlalchemy.orm import Session, aliased, joinedload

from app.api.deps import get_session
from app.api.queries import (
    best_offer_subquery, like_pattern, offer_counts_subquery, with_best_offer,
)
from app.api.routers.offers import Limit, OffsetQ, OfferSort, Price, query_offers
from app.api.schemas import (
    BestOffer, ComparisonOffer, ComparisonOut, ErrorOut, OfferOut, Page, ProductOut, StoreRef,
)
from app.models import Offer, Product, Store

router = APIRouter(tags=["products"])

ProductSort = Literal["price", "-price", "name", "-name", "newest"]
# v1.2 D13: categorías propias (app.taxonomy.CATEGORIES).
Category = Literal["guitarras", "bajos", "amplificadores", "pedales", "pedaleras", "accesorios"]
# v1.5: subcategorías de accesorios (app.taxonomy.SUBCATEGORIES).
Subcategory = Literal["cables", "correas", "forros", "soportes", "cuerdas", "puas", "afinadores",
                      "capos", "limpieza", "interfaces", "ecualizadores", "energia",
                      "inalambricos", "repuestos", "otros"]
_ERRORS = {404: {"model": ErrorOut}, 503: {"model": ErrorOut}}


def _to_product(row) -> ProductOut:
    product, price, currency, in_stock, store_slug, offers_count, stores_count = row
    best = (
        BestOffer(current_price=price, currency=currency, in_stock=in_stock, store_slug=store_slug)
        if price is not None
        else None
    )
    return ProductOut(
        id=product.id, name=product.name, brand=product.brand, model=product.model,
        category=product.category, subcategory=product.subcategory,
        description=product.description,
        image_url=product.image_url, created_at=product.created_at, best_offer=best,
        offers_count=offers_count or 0, stores_count=stores_count or 0,
    )


def _select_product(best, counts):
    return with_best_offer(
        select(
            Product, best.c.current_price, best.c.currency, best.c.in_stock, Store.slug,
            counts.c.offers_count, counts.c.stores_count,
        ),
        best,
        counts,
    )


def _load_product(session: Session, product_id: int) -> ProductOut | None:
    best, counts = best_offer_subquery(), offer_counts_subquery()
    row = session.execute(_select_product(best, counts).where(Product.id == product_id)).first()
    return None if row is None else _to_product(row)


@router.get(
    "/products",
    response_model=Page[ProductOut],
    responses={422: {"model": ErrorOut}, 503: {"model": ErrorOut}},
)
def list_products(
    q: Annotated[str | None, Query(max_length=100)] = None,
    store: str | None = None,
    category: Category | None = None,
    subcategory: Subcategory | None = None,
    source_category: str | None = None,
    brand: Annotated[str | None, Query(max_length=100)] = None,
    min_price: Price = None,
    max_price: Price = None,
    in_stock: bool | None = None,
    min_offers: Annotated[int | None, Query(ge=1)] = None,
    sort: ProductSort | None = None,
    limit: Limit = 20,
    offset: OffsetQ = 0,
    session: Session = Depends(get_session),
):
    if min_price is not None and max_price is not None and max_price < min_price:
        raise HTTPException(status_code=422, detail="max_price debe ser >= min_price")
    best, counts = best_offer_subquery(), offer_counts_subquery()
    conds = []
    if q:
        conds.append(Product.name.ilike(like_pattern(q), escape="\\"))
    if store:
        # Alias propio: `Store` ya está unido a la mejor oferta y no debe correlacionarse.
        offer_store = aliased(Store)
        conds.append(
            exists().where(
                Offer.product_id == Product.id,
                Offer.is_listed.is_(True),
                Offer.store_id == offer_store.id,
                offer_store.slug == store,
            )
        )
    if category:
        conds.append(Product.category == category)
    if subcategory:
        conds.append(Product.subcategory == subcategory)
    if source_category:
        conds.append(
            exists().where(
                Offer.product_id == Product.id,
                Offer.is_listed.is_(True),
                literal(source_category) == any_(Offer.source_categories),
            )
        )
    if brand and brand.strip():
        # v0.7 D15: igualdad sin mayúsculas ni espacios; sin marca nunca coincide.
        conds.append(func.lower(func.trim(Product.brand)) == brand.strip().lower())
    if min_price is not None:
        conds.append(best.c.current_price >= min_price)
    if max_price is not None:
        conds.append(best.c.current_price <= max_price)
    if in_stock is not None:
        conds.append(best.c.in_stock == in_stock)
    if min_offers is not None:
        conds.append(func.coalesce(counts.c.offers_count, 0) >= min_offers)

    # D11/D13: el conteo y el listado comparten relación y predicados.
    total = session.execute(
        with_best_offer(select(func.count(Product.id)), best, counts).where(*conds)
    ).scalar_one()
    order = {
        "price": (best.c.current_price.asc().nulls_last(),),
        "-price": (best.c.current_price.desc().nulls_last(),),
        "name": (Product.name.asc(),),
        "-name": (Product.name.desc(),),
        "newest": (Product.created_at.desc(),),
    }.get(sort or "", ())
    rows = session.execute(
        _select_product(best, counts)
        .where(*conds)
        .order_by(*order, Product.id.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return Page[ProductOut](
        items=[_to_product(r) for r in rows], total=total, limit=limit, offset=offset
    )


@router.get("/products/{product_id}", response_model=ProductOut, responses=_ERRORS)
def get_product(product_id: int, session: Session = Depends(get_session)):
    product = _load_product(session, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="producto no encontrado")
    return product


@router.get("/products/{product_id}/offers", response_model=Page[OfferOut], responses=_ERRORS)
def get_product_offers(
    product_id: int,
    sort: OfferSort | None = None,
    limit: Limit = 20,
    offset: OffsetQ = 0,
    include_unlisted: bool = False,
    session: Session = Depends(get_session),
):
    if session.execute(select(Product.id).where(Product.id == product_id)).first() is None:
        raise HTTPException(status_code=404, detail="producto no encontrado")
    return query_offers(
        session, product_id=product_id, q=None, store=None, source_category=None, min_price=None,
        max_price=None, in_stock=None, sort=sort, limit=limit, offset=offset,
        include_unlisted=include_unlisted,
    )


def _money(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), ".2f")


@router.get("/products/{product_id}/comparison", response_model=ComparisonOut, responses=_ERRORS)
def compare_product(product_id: int, session: Session = Depends(get_session)):
    """D11 de v0.5: dos fases (moneda base, luego stock/precio/id) y una única referencia."""
    product = _load_product(session, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="producto no encontrado")
    offers = (
        session.execute(
            select(Offer).where(Offer.product_id == product_id)
            .options(joinedload(Offer.store)).order_by(Offer.id)
        )
        .scalars()
        .all()
    )
    unlisted = [OfferOut.model_validate(o) for o in offers if not o.is_listed]
    offers = [o for o in offers if o.is_listed]  # v1.0 D13
    if not offers:
        return ComparisonOut(product=product, currency=None, offers=[], other_currency_offers=[],
                             unlisted_offers=unlisted)
    base = offers[0].currency  # fase 1: moneda de la oferta de menor id
    same = sorted(
        (o for o in offers if o.currency == base),
        key=lambda o: (not o.in_stock, o.current_price, o.id),  # fase 2
    )
    ref = same[0].current_price  # única referencia; > 0 por el CHECK de la base
    items = []
    for index, o in enumerate(same):
        diff = o.current_price - ref
        pct = (diff / ref * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if pct == 0:
            pct = Decimal("0.0")  # evita "-0.0"
        items.append(ComparisonOffer(
            offer_id=o.id,
            store=StoreRef.model_validate(o.store),
            current_price=o.current_price,
            currency=o.currency,
            in_stock=o.in_stock,
            product_url=o.product_url,
            diff_amount=_money(diff),
            diff_pct=format(pct, ".1f"),
            is_best=index == 0,
        ))
    other = [OfferOut.model_validate(o) for o in offers if o.currency != base]
    return ComparisonOut(product=product, currency=base, offers=items, other_currency_offers=other,
                         unlisted_offers=unlisted)

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import any_, exists, func, literal, select
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.queries import best_offer_subquery, like_pattern, with_best_offer
from app.api.routers.offers import Limit, OffsetQ, OfferSort, Price, query_offers
from app.api.schemas import BestOffer, ErrorOut, OfferOut, Page, ProductOut
from app.models import Offer, Product, Store

router = APIRouter(tags=["products"])

ProductSort = Literal["price", "-price", "name", "-name", "newest"]
_ERRORS = {404: {"model": ErrorOut}, 503: {"model": ErrorOut}}


def _to_product(row) -> ProductOut:
    product, price, currency, in_stock, store_slug = row
    best = (
        BestOffer(current_price=price, currency=currency, in_stock=in_stock, store_slug=store_slug)
        if price is not None
        else None
    )
    return ProductOut(
        id=product.id, name=product.name, brand=product.brand, model=product.model,
        category=product.category, description=product.description,
        image_url=product.image_url, created_at=product.created_at, best_offer=best,
    )


def _select_product(best):
    return with_best_offer(
        select(Product, best.c.current_price, best.c.currency, best.c.in_stock, Store.slug), best
    )


@router.get(
    "/products",
    response_model=Page[ProductOut],
    responses={422: {"model": ErrorOut}, 503: {"model": ErrorOut}},
)
def list_products(
    q: Annotated[str | None, Query(max_length=100)] = None,
    store: str | None = None,
    category: str | None = None,
    min_price: Price = None,
    max_price: Price = None,
    in_stock: bool | None = None,
    sort: ProductSort | None = None,
    limit: Limit = 20,
    offset: OffsetQ = 0,
    session: Session = Depends(get_session),
):
    if min_price is not None and max_price is not None and max_price < min_price:
        raise HTTPException(status_code=422, detail="max_price debe ser >= min_price")
    best = best_offer_subquery()
    conds = []
    if q:
        conds.append(Product.name.ilike(like_pattern(q), escape="\\"))
    if store:
        conds.append(
            exists().where(
                Offer.product_id == Product.id,
                Offer.store_id == Store.id,
                Store.slug == store,
            )
        )
    if category:
        conds.append(
            exists().where(
                Offer.product_id == Product.id,
                literal(category) == any_(Offer.source_categories),
            )
        )
    if min_price is not None:
        conds.append(best.c.current_price >= min_price)
    if max_price is not None:
        conds.append(best.c.current_price <= max_price)
    if in_stock is not None:
        conds.append(best.c.in_stock == in_stock)

    # D11/D13: el conteo y el listado comparten relación y predicados.
    total = session.execute(
        with_best_offer(select(func.count(Product.id)), best).where(*conds)
    ).scalar_one()
    order = {
        "price": (best.c.current_price.asc().nulls_last(),),
        "-price": (best.c.current_price.desc().nulls_last(),),
        "name": (Product.name.asc(),),
        "-name": (Product.name.desc(),),
        "newest": (Product.created_at.desc(),),
    }.get(sort or "", ())
    rows = session.execute(
        _select_product(best)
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
    best = best_offer_subquery()
    row = session.execute(_select_product(best).where(Product.id == product_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="producto no encontrado")
    return _to_product(row)


@router.get("/products/{product_id}/offers", response_model=Page[OfferOut], responses=_ERRORS)
def get_product_offers(
    product_id: int,
    sort: OfferSort | None = None,
    limit: Limit = 20,
    offset: OffsetQ = 0,
    session: Session = Depends(get_session),
):
    if session.execute(select(Product.id).where(Product.id == product_id)).first() is None:
        raise HTTPException(status_code=404, detail="producto no encontrado")
    return query_offers(
        session, product_id=product_id, q=None, store=None, category=None, min_price=None,
        max_price=None, in_stock=None, sort=sort, limit=limit, offset=offset,
    )

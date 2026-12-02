from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import any_, func, literal, select
from sqlalchemy.orm import Session, contains_eager

from app.api.deps import get_session
from app.api.queries import like_pattern
from app.api.schemas import ErrorOut, OfferOut, Page
from app.models import Offer, Store

router = APIRouter(tags=["offers"])

Limit = Annotated[int, Query(ge=1, le=100)]
OffsetQ = Annotated[int, Query(ge=0, le=10_000)]
Price = Annotated[Decimal | None, Query(ge=0, max_digits=12, decimal_places=2)]
OfferSort = Literal["price", "-price", "name", "-name", "newest"]

_ORDER = {
    "price": (Offer.current_price.asc(),),
    "-price": (Offer.current_price.desc(),),
    "name": (Offer.original_name.asc(),),
    "-name": (Offer.original_name.desc(),),
    "newest": (Offer.first_seen_at.desc(),),
}


def query_offers(
    session: Session,
    *,
    product_id: int | None,
    q: str | None,
    store: str | None,
    source_category: str | None,
    min_price: Decimal | None,
    max_price: Decimal | None,
    in_stock: bool | None,
    sort: str | None,
    limit: int,
    offset: int,
    include_unlisted: bool = False,
) -> Page[OfferOut]:
    if min_price is not None and max_price is not None and max_price < min_price:
        raise HTTPException(status_code=422, detail="max_price debe ser >= min_price")
    conds = [] if include_unlisted else [Offer.is_listed.is_(True)]  # v1.0 D3
    if product_id is not None:
        conds.append(Offer.product_id == product_id)
    if q:
        conds.append(Offer.original_name.ilike(like_pattern(q), escape="\\"))
    if store:
        conds.append(Store.slug == store)
    if source_category:
        conds.append(literal(source_category) == any_(Offer.source_categories))
    if min_price is not None:
        conds.append(Offer.current_price >= min_price)
    if max_price is not None:
        conds.append(Offer.current_price <= max_price)
    if in_stock is not None:
        conds.append(Offer.in_stock == in_stock)

    total = session.execute(
        select(func.count(Offer.id)).join(Store, Store.id == Offer.store_id).where(*conds)
    ).scalar_one()
    order = (*_ORDER.get(sort or "", ()), Offer.id.asc())
    rows = (
        session.execute(
            select(Offer)
            .join(Store, Store.id == Offer.store_id)
            .options(contains_eager(Offer.store))
            .where(*conds)
            .order_by(*order)
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return Page[OfferOut](
        items=[OfferOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
    )


@router.get(
    "/offers",
    response_model=Page[OfferOut],
    responses={422: {"model": ErrorOut}, 503: {"model": ErrorOut}},
)
def list_offers(
    product_id: int | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    store: str | None = None,
    source_category: str | None = None,
    min_price: Price = None,
    max_price: Price = None,
    in_stock: bool | None = None,
    sort: OfferSort | None = None,
    limit: Limit = 20,
    offset: OffsetQ = 0,
    include_unlisted: bool = False,
    session: Session = Depends(get_session),
):
    return query_offers(
        session, product_id=product_id, q=q, store=store, source_category=source_category,
        min_price=min_price, max_price=max_price, in_stock=in_stock, sort=sort,
        limit=limit, offset=offset, include_unlisted=include_unlisted,
    )

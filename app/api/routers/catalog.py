"""Facetas del catálogo y mayores descuentos (v0.7, D5, D6, D11, D12, D14)."""
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import and_, exists, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.routers.offers import Limit, OffsetQ
from app.api.routers.products import Category, Subcategory
from app.api.schemas import Deal, ErrorOut, Facet, FacetsOut, Page, StoreRef
from app.models import Offer, PriceHistory, Product, Store

router = APIRouter(tags=["catalog"])


@router.get("/facets", response_model=FacetsOut, responses={503: {"model": ErrorOut}})
def facets(
    category: Category | None = None,
    subcategory: Subcategory | None = None,
    session: Session = Depends(get_session),
):
    """D14: productos distintos por marca normalizada y por categoría propia.

    v1.8: las marcas se cuentan dentro de la categoría (y subcategoría) elegida, sobre
    productos con alguna oferta publicada; las categorías y subcategorías siguen siendo
    globales para que los chips no cambien al navegar.
    """
    listed = exists().where(Offer.product_id == Product.id, Offer.is_listed.is_(True))
    scope = [listed]
    if category:
        scope.append(Product.category == category)
    if subcategory:
        scope.append(Product.subcategory == subcategory)
    trimmed = func.trim(Product.brand)
    key = func.lower(trimmed)
    forms = (
        select(key.label("k"), trimmed.label("form"), func.count().label("n"))
        .where(Product.brand.isnot(None), trimmed != "", *scope)
        .group_by(key, trimmed)
        .subquery()
    )
    # Forma más frecuente de cada marca (empate: orden binario "C", independiente del locale).
    ranked = select(
        forms.c.form,
        func.sum(forms.c.n).over(partition_by=forms.c.k).label("total"),
        func.row_number().over(
            partition_by=forms.c.k, order_by=(forms.c.n.desc(), forms.c.form.collate("C").asc())
        ).label("rn"),
    ).subquery()
    brands = session.execute(
        select(ranked.c.form, ranked.c.total).where(ranked.c.rn == 1)
        .order_by(ranked.c.total.desc(), ranked.c.form.asc())
    ).all()
    # v1.2 D4/D13: categorías propias, contando productos con alguna oferta publicada.
    n = func.count(Product.id)
    categories = session.execute(
        select(Product.category, n).where(Product.category.isnot(None), listed)
        .group_by(Product.category).order_by(n.desc(), Product.category.asc())
    ).all()
    subcategories = session.execute(
        select(Product.subcategory, n)
        .where(Product.category == "accesorios", Product.subcategory.isnot(None), listed)
        .group_by(Product.subcategory).order_by(n.desc(), Product.subcategory.asc())
    ).all()
    return FacetsOut(
        brands=[Facet(name=b, count=int(c)) for b, c in brands],
        categories=[Facet(name=c, count=int(k)) for c, k in categories],
        subcategories=[Facet(name=s, count=int(k)) for s, k in subcategories],
    )


@router.get("/deals", response_model=Page[Deal], responses={503: {"model": ErrorOut}})
def deals(limit: Limit = 20, offset: OffsetQ = 0, session: Session = Depends(get_session)):
    """D6/D12: precio actual bajo el máximo histórico de la oferta en su moneda actual."""
    ranked = (
        select(
            PriceHistory.offer_id, PriceHistory.price, PriceHistory.observed_at,
            func.row_number().over(
                partition_by=PriceHistory.offer_id,
                order_by=(PriceHistory.price.desc(), PriceHistory.observed_at.asc(),
                          PriceHistory.id.asc()),
            ).label("rn"),
        )
        .join(Offer, and_(Offer.id == PriceHistory.offer_id,
                          Offer.currency == PriceHistory.currency))
        .subquery()
    )
    pct = (ranked.c.price - Offer.current_price) * 100 / ranked.c.price
    base = (
        select(Offer, Product.name, Product.image_url, ranked.c.price, ranked.c.observed_at, pct.label("pct"))
        .join(ranked, ranked.c.offer_id == Offer.id)
        .join(Product, Product.id == Offer.product_id)
        .join(Store, Store.id == Offer.store_id)
        .where(ranked.c.rn == 1, Offer.in_stock.is_(True), Offer.is_listed.is_(True),
               ranked.c.price > Offer.current_price)
    )
    total = session.execute(select(func.count()).select_from(base.subquery())).scalar_one()
    rows = session.execute(
        base.order_by(pct.desc(), Offer.id.asc()).limit(limit).offset(offset)
    ).all()
    items = [
        Deal(
            offer_id=o.id, product_id=o.product_id, product_name=name, image_url=image,
            store=StoreRef.model_validate(o.store), currency=o.currency,
            current_price=o.current_price, max_price=max_price, max_at=max_at,
            discount_pct=format(
                Decimal(p).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP), ".1f"),
        )
        for o, name, image, max_price, max_at, p in rows
    ]
    return Page[Deal](items=items, total=total, limit=limit, offset=offset)

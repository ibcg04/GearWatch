"""Modelos Pydantic de respuesta (D9, D11)."""
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, PlainSerializer

# D9: el precio sale como texto con 2 decimales y OpenAPI lo declara `string`.
Money = Annotated[
    Decimal,
    PlainSerializer(lambda d: format(d, ".2f"), return_type=str, when_used="json"),
]

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class StoreRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    slug: str
    name: str


class LastRun(BaseModel):
    status: str
    started_at: datetime
    finished_at: datetime | None
    is_stale: bool


class StoreOut(StoreRef):
    website_url: str
    is_active: bool
    last_run: LastRun | None = None


class OfferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    store: StoreRef
    external_id: str
    original_name: str
    current_price: Money
    currency: str
    product_url: str
    in_stock: bool
    source_categories: list[str]
    first_seen_at: datetime
    last_checked_at: datetime
    is_listed: bool = True
    last_seen_at: datetime | None = None
    image_url: str | None = None


class BestOffer(BaseModel):
    current_price: Money
    currency: str
    in_stock: bool
    store_slug: str


class ProductOut(BaseModel):
    id: int
    name: str
    brand: str | None
    model: str | None
    category: str | None
    subcategory: str | None = None
    description: str | None
    image_url: str | None
    created_at: datetime
    best_offer: BestOffer | None
    offers_count: int
    stores_count: int


class ComparisonOffer(BaseModel):
    offer_id: int
    store: StoreRef
    current_price: Money
    currency: str
    in_stock: bool
    product_url: str
    diff_amount: str
    diff_pct: str
    is_best: bool


class ComparisonOut(BaseModel):
    product: ProductOut
    currency: str | None
    offers: list[ComparisonOffer]
    other_currency_offers: list[OfferOut]
    unlisted_offers: list[OfferOut] = []


class HealthOut(BaseModel):
    status: str


class ErrorOut(BaseModel):
    detail: str


# --- v0.6: historial (D14) ----------------------------------------------------


class HistoryPoint(BaseModel):
    observed_at: datetime
    price: Money
    currency: str
    in_stock: bool


class PriceStats(BaseModel):
    currency: str
    min_price: Money
    min_at: datetime
    max_price: Money
    max_at: datetime
    first_price: Money
    first_at: datetime
    last_price: Money
    last_at: datetime
    points: int


class ProductPriceStats(BaseModel):
    product_id: int
    stats: list[PriceStats]


class PriceChange(BaseModel):
    offer_id: int
    product_id: int
    store_slug: str
    observed_at: datetime
    currency: str
    price: Money
    previous_price: Money
    in_stock: bool
    previous_in_stock: bool
    kind: str  # price | availability | both | currency


# --- v0.7: catálogo (D11, D13, D14) -------------------------------------------


class Facet(BaseModel):
    name: str
    count: int


class FacetsOut(BaseModel):
    brands: list[Facet]
    categories: list[Facet]
    subcategories: list[Facet] = []  # v1.5: de accesorios


class Deal(BaseModel):
    offer_id: int
    product_id: int
    product_name: str
    image_url: str | None = None
    store: StoreRef
    currency: str
    current_price: Money
    max_price: Money
    max_at: datetime
    discount_pct: str


class OfferSeries(BaseModel):
    offer_id: int
    store: StoreRef
    points: list[HistoryPoint]


class ProductHistoryOut(BaseModel):
    product_id: int
    currency: str | None
    series: list[OfferSeries]

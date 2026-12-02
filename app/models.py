"""Modelo de datos: Store, Product, Offer (v0.3), SourceRun (v0.5), PriceHistory (v0.6)."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    ARRAY, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Numeric, String,
    Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Store(Base):
    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    website_url: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    last_full_scan_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    brand: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(Text)
    # v0.5 (D7, D8b): identidad normalizada, inmutable una vez asignada.
    match_key: Mapped[str | None] = mapped_column(Text)
    subcategory: Mapped[str | None] = mapped_column(Text)  # v1.5: solo para accesorios
    match_locked: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    offers: Mapped[list["Offer"]] = relationship(back_populates="product")

    __table_args__ = (
        Index(
            "uq_products_match_key",
            "match_key",
            unique=True,
            postgresql_where=text("match_key IS NOT NULL"),
        ),
    )


class Offer(Base):
    __tablename__ = "offers"
    __table_args__ = (
        UniqueConstraint("store_id", "external_id", name="uq_offers_store_external"),
        CheckConstraint("current_price > 0", name="ck_offers_price_positive"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="ck_offers_currency_format"),
        Index("ix_offers_store_listed", "store_id", "is_listed"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"))
    external_id: Mapped[str] = mapped_column(Text)
    original_name: Mapped[str] = mapped_column(Text)
    current_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    product_url: Mapped[str] = mapped_column(Text)
    in_stock: Mapped[bool] = mapped_column(Boolean)
    source_categories: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'")
    )
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    is_listed: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    image_url: Mapped[str | None] = mapped_column(Text)  # v1.1
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    product: Mapped[Product] = relationship(back_populates="offers")
    store: Mapped[Store] = relationship()


class SourceRun(Base):
    """Una ejecución de una fuente (v0.5, D10)."""

    __tablename__ = "source_runs"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'ok', 'error')", name="ck_source_runs_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Text)
    error_type: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    received: Mapped[int | None] = mapped_column()
    created: Mapped[int | None] = mapped_column()
    updated: Mapped[int | None] = mapped_column()
    price_changes: Mapped[int | None] = mapped_column()
    availability_changes: Mapped[int | None] = mapped_column()
    delisted: Mapped[int | None] = mapped_column()
    delist_skipped_reason: Mapped[str | None] = mapped_column(Text)

    store: Mapped[Store] = relationship()


class PriceHistory(Base):
    """Un punto por creación o cambio de precio/moneda/stock de una oferta (v0.6, D1-D3)."""

    __tablename__ = "price_history"
    __table_args__ = (
        UniqueConstraint("offer_id", "observed_at", name="uq_price_history_offer_observed"),
        CheckConstraint("price > 0", name="ck_price_history_price_positive"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="ck_price_history_currency_format"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    in_stock: Mapped[bool] = mapped_column(Boolean)

    offer: Mapped[Offer] = relationship()


# --- v0.8: usuarios, favoritos y alertas --------------------------------------


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AuthToken(Base):
    """D3: solo se guarda sha256 del token."""

    __tablename__ = "auth_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginAttempt(Base):
    """D5/D15: intentos fallidos por correo e IP."""

    __tablename__ = "login_attempts"
    __table_args__ = (
        Index("ix_login_attempts_email_at", "email", "attempted_at"),
        Index("ix_login_attempts_ip_at", "ip", "attempted_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(Text)
    ip: Mapped[str] = mapped_column(Text)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Watch(Base):
    """D6/D13/D18: favorito con precio objetivo opcional."""

    __tablename__ = "watches"
    __table_args__ = (
        UniqueConstraint("user_id", "product_id", name="uq_watches_user_product"),
        CheckConstraint("target_price IS NULL OR target_price > 0", name="ck_watches_target_positive"),
        CheckConstraint("(target_price IS NULL) = (currency IS NULL)", name="ck_watches_target_currency"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="ck_watches_currency_format"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    target_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    notified_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    alert_cycle: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    product: Mapped[Product] = relationship()
    user: Mapped[User] = relationship()


class Notification(Base):
    """D8/D13/D14: bandeja de salida de correos."""

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("watch_id", "alert_cycle", "price", name="uq_notifications_cycle_price"),
        UniqueConstraint("verification_id", name="uq_notifications_verification"),
        CheckConstraint(
            "status IN ('pending', 'sending', 'sent', 'failed')", name="ck_notifications_status"
        ),
        CheckConstraint("kind IN ('price_alert', 'verify')", name="ck_notifications_kind"),
        CheckConstraint(
            "(kind = 'price_alert' AND watch_id IS NOT NULL AND offer_id IS NOT NULL "
            "AND alert_cycle IS NOT NULL AND price IS NOT NULL AND currency IS NOT NULL "
            "AND verification_id IS NULL) OR "
            "(kind = 'verify' AND verification_id IS NOT NULL AND watch_id IS NULL "
            "AND offer_id IS NULL AND alert_cycle IS NULL AND price IS NULL AND currency IS NULL)",
            name="ck_notifications_kind_fields",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(Text, server_default=text("'price_alert'"))
    watch_id: Mapped[int | None] = mapped_column(ForeignKey("watches.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    offer_id: Mapped[int | None] = mapped_column(ForeignKey("offers.id"))
    alert_cycle: Mapped[int | None] = mapped_column()
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    verification_id: Mapped[int | None] = mapped_column(
        ForeignKey("email_verifications.id", ondelete="CASCADE"))
    payload: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(Text, server_default=text("'pending'"))
    attempts: Mapped[int] = mapped_column(server_default=text("0"))
    last_error: Mapped[str | None] = mapped_column(Text)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EmailVerification(Base):
    """v1.0 D4/D11: token de verificación; solo se guarda su sha256."""

    __tablename__ = "email_verifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

from sqlalchemy import Boolean, Integer
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Competitor(Base):
    """A competitor Shopify store, e.g. https://example-store.com"""

    __tablename__ = "competitors"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    base_url: Mapped[str] = mapped_column(String(500), unique=True)
    shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    products: Mapped[list["Product"]] = relationship(
        back_populates="competitor", cascade="all, delete-orphan"
    )


class Product(Base):
    """A product from a store's product list."""

    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("competitor_id", "handle"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    competitor_id: Mapped[int] = mapped_column(
        ForeignKey("competitors.id", ondelete="CASCADE"), index=True
    )
    shopify_product_id: Mapped[int] = mapped_column(BigInteger)
    handle: Mapped[str] = mapped_column(String(300))
    title: Mapped[str] = mapped_column(String(500))
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    competitor: Mapped[Competitor] = relationship(back_populates="products")
    variants: Mapped[list["Variant"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )


class Variant(Base):
    """Shopify sets prices per variant, so tracking happens at this level."""

    __tablename__ = "variants"
    __table_args__ = (UniqueConstraint("product_id", "shopify_variant_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), index=True
    )
    shopify_variant_id: Mapped[int] = mapped_column(BigInteger)
    title: Mapped[str] = mapped_column(String(300))
    units_sold_30d: Mapped[int | None] = mapped_column(Integer, nullable=True)

    product: Mapped[Product] = relationship(back_populates="variants")
    snapshots: Mapped[list["PriceSnapshot"]] = relationship(
        back_populates="variant", cascade="all, delete-orphan"
    )


class PriceSnapshot(Base):
    """One row per check. Comparing with the previous row shows the change."""

    __tablename__ = "price_history"
    __table_args__ = (
        Index("ix_price_history_variant_captured", "variant_id", "captured_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    variant_id: Mapped[int] = mapped_column(
        ForeignKey("variants.id", ondelete="CASCADE")
    )
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    compare_at_price: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    available: Mapped[bool] = mapped_column(Boolean)
    quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    variant: Mapped[Variant] = relationship(back_populates="snapshots")

class ListingSuggestion(Base):
    """Gemini-generated listing suggestion for one of our own products."""

    __tablename__ = "listing_suggestions"

    id: Mapped[int] = mapped_column(primary_key=True)
    shopify_product_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    handle: Mapped[str] = mapped_column(String(300))
    current_title: Mapped[str] = mapped_column(String(500))
    suggested_title: Mapped[str] = mapped_column(String(500))
    suggested_description: Mapped[str] = mapped_column(String(2000))
    notes: Mapped[str] = mapped_column(String(2000))
    source_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

class ReturnSuggestion(Base):
    """Recommendation for a customer return request. The owner decides in Shopify."""

    __tablename__ = "return_suggestions"

    id: Mapped[int] = mapped_column(primary_key=True)
    shopify_return_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    return_name: Mapped[str] = mapped_column(String(100))
    order_name: Mapped[str] = mapped_column(String(100))
    recommendation: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

class AbandonedCheckout(Base):
    """Owner view of an abandoned checkout. No customer name, email, phone or address is stored."""

    __tablename__ = "abandoned_checkouts"

    id: Mapped[int] = mapped_column(primary_key=True)
    shopify_checkout_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(10))
    items_summary: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

class Shop(Base):
    """A store that owns tracked competitors. One row per store."""

    __tablename__ = "shops"

    id: Mapped[int] = mapped_column(primary_key=True)
    domain: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

class WebhookEvent(Base):
    """One received Shopify webhook. The payload is never stored, only the id, topic and time."""

    __tablename__ = "webhook_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(120), unique=True)
    topic: Mapped[str] = mapped_column(String(80))
    shop_domain: Mapped[str] = mapped_column(String(200))
    resource_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class OrderLine(Base):
    """One line of an own-store order. Only ids, quantity and dates are kept, never customer data."""

    __tablename__ = "order_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    shopify_order_id: Mapped[int] = mapped_column(BigInteger, index=True)
    shopify_line_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    shopify_variant_id: Mapped[int | None] = mapped_column(BigInteger, index=True, nullable=True)
    quantity: Mapped[int] = mapped_column(Integer)
    order_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    refunded_quantity: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

class InventoryItemLink(Base):
    """Maps a Shopify inventory item to one of our variants, so stock events can find the right row."""

    __tablename__ = "inventory_item_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("variants.id"), unique=True)
    inventory_item_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)


class InventoryLevel(Base):
    """Available quantity of one inventory item at one location. No customer data."""

    __tablename__ = "inventory_levels"

    id: Mapped[int] = mapped_column(primary_key=True)
    inventory_item_id: Mapped[int] = mapped_column(BigInteger, index=True)
    location_id: Mapped[int] = mapped_column(BigInteger)
    available: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

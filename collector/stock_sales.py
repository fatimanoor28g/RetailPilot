import math
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import Competitor, PriceSnapshot, Product, Variant

LEAD_TIME_DAYS = 14  # days from placing an order to receiving the stock
SAFETY_DAYS = 7      # extra days of stock to keep as a buffer
SALES_WINDOW_DAYS = 30


def estimate_sales_from_stock_drops(
    session: Session, competitor: Competitor, days: int = SALES_WINDOW_DAYS
) -> dict[int, int]:
    """Units sold per Shopify variant ID, estimated from stock decreases between checks.

    Restocks (increases) are ignored. Returns a dict keyed by Shopify variant ID.
    """
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = session.execute(
        select(Variant.shopify_variant_id, PriceSnapshot.quantity)
        .select_from(PriceSnapshot)
        .join(Variant, PriceSnapshot.variant_id == Variant.id)
        .join(Product, Variant.product_id == Product.id)
        .where(
            Product.competitor_id == competitor.id,
            PriceSnapshot.quantity.is_not(None),
            PriceSnapshot.captured_at >= since,
        )
        .order_by(Variant.shopify_variant_id, PriceSnapshot.captured_at, PriceSnapshot.id)
    ).all()

    sales: dict[int, int] = {}
    prev_id = None
    prev_qty = None
    for variant_id, qty in rows:
        if variant_id == prev_id and qty < prev_qty:
            sales[variant_id] = sales.get(variant_id, 0) + (prev_qty - qty)
        prev_id = variant_id
        prev_qty = qty
    return sales


def apply_sales(session: Session, competitor: Competitor, sales: dict[int, int]) -> None:
    """Stores the 30-day unit count on every variant of this store."""
    variants = session.scalars(
        select(Variant)
        .join(Product, Variant.product_id == Product.id)
        .where(Product.competitor_id == competitor.id)
    ).all()
    for variant in variants:
        variant.units_sold_30d = sales.get(variant.shopify_variant_id, 0)


def reorder_suggestion(quantity: int | None, units_sold: int | None) -> tuple:
    """Returns (days_left, suggested_order). Both are None when there is no sales data."""
    if quantity is None or not units_sold:
        return None, None
    daily = units_sold / SALES_WINDOW_DAYS
    days_left = 0.0 if quantity <= 0 else round(quantity / daily, 1)
    target = daily * (LEAD_TIME_DAYS + SAFETY_DAYS)
    suggested = max(0, math.ceil(target - quantity))
    return days_left, suggested

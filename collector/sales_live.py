from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from config import OWN_STORE_DOMAIN
from db.models import Competitor, OrderLine, Product, Variant

SALES_WINDOW_DAYS = 30


def _parse_time(value):
    if not value:
        return None
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _refunded_by_line(payload: dict) -> dict[int, int]:
    """Total refunded quantity per line item id, from the refunds attached to the order."""
    totals: dict[int, int] = {}
    for refund in payload.get("refunds") or []:
        for item in refund.get("refund_line_items") or []:
            line_id = item.get("line_item_id")
            qty = item.get("quantity")
            if isinstance(line_id, int) and isinstance(qty, int):
                totals[line_id] = totals.get(line_id, 0) + qty
    return totals


def apply_order(session: Session, payload: dict) -> set[int]:
    """Replaces the stored lines of one order with its current lines and refunds.

    Returns every variant id that was in the order before or after the change, so the caller can refresh them.
    """
    order_id = payload.get("id")
    if not isinstance(order_id, int):
        return set()

    created = _parse_time(payload.get("created_at")) or datetime.now(timezone.utc)
    cancelled = payload.get("cancelled_at") is not None
    refunded = _refunded_by_line(payload)
    previous = session.scalars(
        select(OrderLine.shopify_variant_id).where(OrderLine.shopify_order_id == order_id)
    ).all()
    session.execute(delete(OrderLine).where(OrderLine.shopify_order_id == order_id))

    touched = {v for v in previous if v is not None}
    for item in payload.get("line_items") or []:
        variant_id = item.get("variant_id") if isinstance(item.get("variant_id"), int) else None
        line_id = item.get("id") if isinstance(item.get("id"), int) else None
        quantity = item.get("quantity") if isinstance(item.get("quantity"), int) else 0
        session.add(OrderLine(
            shopify_order_id=order_id,
            shopify_line_id=line_id,
            shopify_variant_id=variant_id,
            quantity=quantity,
            refunded_quantity=min(refunded.get(line_id, 0), quantity),
            order_created_at=created,
            cancelled=cancelled,
        ))
        if variant_id is not None:
            touched.add(variant_id)
    session.flush()
    return touched


def refresh_units_sold(session: Session, variant_ids: set[int]) -> int:
    """Recalculates net units sold in the last 30 days for the own store's variants only."""
    ids = [v for v in variant_ids if v is not None]
    if not ids:
        return 0

    since = datetime.now(timezone.utc) - timedelta(days=SALES_WINDOW_DAYS)
    net = OrderLine.quantity - OrderLine.refunded_quantity
    rows = session.execute(
        select(OrderLine.shopify_variant_id, func.sum(net))
        .where(
            OrderLine.shopify_variant_id.in_(ids),
            OrderLine.cancelled.is_(False),
            OrderLine.order_created_at >= since,
        )
        .group_by(OrderLine.shopify_variant_id)
    ).all()
    totals = {variant_id: int(qty) for variant_id, qty in rows}

    own_url = f"https://{OWN_STORE_DOMAIN}"
    variants = session.scalars(
        select(Variant)
        .join(Product, Product.id == Variant.product_id)
        .join(Competitor, Competitor.id == Product.competitor_id)
        .where(Variant.shopify_variant_id.in_(ids), Competitor.base_url == own_url)
    ).all()
    for variant in variants:
        variant.units_sold_30d = max(totals.get(variant.shopify_variant_id, 0), 0)
    return len(variants)

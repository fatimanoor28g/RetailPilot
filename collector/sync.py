import math
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import Competitor, PriceSnapshot, Product, Variant

LEAD_TIME_DAYS = 14  # days from placing an order to receiving the stock
SAFETY_DAYS = 7      # extra days of stock to keep as a buffer
SALES_WINDOW_DAYS = 30


def _get_or_create_product(session: Session, competitor: Competitor, item: dict) -> Product:
    product = session.scalar(
        select(Product).where(
            Product.competitor_id == competitor.id,
            Product.handle == item["handle"],
        )
    )
    if product is None:
        product = Product(
            competitor=competitor,
            shopify_product_id=item["id"],
            handle=item["handle"],
            title=item["title"],
        )
        session.add(product)
        session.flush()
    else:
        product.title = item["title"]
    return product


def _get_or_create_variant(session: Session, product: Product, v: dict) -> Variant:
    variant = session.scalar(
        select(Variant).where(
            Variant.product_id == product.id,
            Variant.shopify_variant_id == v["id"],
        )
    )
    if variant is None:
        variant = Variant(
            product=product,
            shopify_variant_id=v["id"],
            title=v.get("title") or "Default Title",
        )
        session.add(variant)
        session.flush()
    return variant


def _last_snapshot(session: Session, variant: Variant) -> PriceSnapshot | None:
    return session.scalar(
        select(PriceSnapshot)
        .where(PriceSnapshot.variant_id == variant.id)
        .order_by(PriceSnapshot.captured_at.desc(), PriceSnapshot.id.desc())
        .limit(1)
    )


def _find_variant(session: Session, competitor: Competitor, item: dict, v: dict) -> Variant | None:
    product = session.scalar(
        select(Product).where(
            Product.competitor_id == competitor.id,
            Product.handle == item["handle"],
        )
    )
    if product is None:
        return None
    return session.scalar(
        select(Variant).where(
            Variant.product_id == product.id,
            Variant.shopify_variant_id == v["id"],
        )
    )


def find_low_stock(session: Session, competitor: Competitor, products: list[dict], threshold: int) -> list[dict]:
    """Returns variants that just dropped to or below the threshold.

    Call this BEFORE sync_competitor, so the last saved snapshot is the previous state.
    """
    low = []
    for item in products:
        for v in item.get("variants", []):
            quantity = v.get("quantity")
            if quantity is None or quantity > threshold:
                continue
            variant = _find_variant(session, competitor, item, v)
            previous = _last_snapshot(session, variant) if variant is not None else None
            if previous is None or previous.quantity is None or previous.quantity > threshold:
                low.append({
                    "product": item["title"],
                    "variant": v.get("title") or "Default Title",
                    "quantity": quantity,
                    "shopify_variant_id": v["id"],
                })
    return low


def sync_competitor(session: Session, competitor: Competitor, products: list[dict]) -> list[dict]:
    """Saves a new snapshot for every variant and returns the real changes found."""
    changes = []
    for item in products:
        product = _get_or_create_product(session, competitor, item)
        for v in item.get("variants", []):
            variant = _get_or_create_variant(session, product, v)
            price = Decimal(str(v["price"]))
            compare_at = (
                Decimal(str(v["compare_at_price"])) if v.get("compare_at_price") else None
            )
            available = bool(v.get("available"))

            previous = _last_snapshot(session, variant)
            if previous is not None and (
                previous.price != price or previous.available != available
            ):
                changes.append({
                    "product": product.title,
                    "variant": variant.title,
                    "old": f"{previous.price} ({'in stock' if previous.available else 'out of stock'})",
                    "new": f"{price} ({'in stock' if available else 'out of stock'})",
                })

            session.add(
                PriceSnapshot(
                    variant=variant,
                    price=price,
                    compare_at_price=compare_at,
                    available=available,
                    quantity=v.get("quantity"),
                )
            )
    return changes


def apply_sales(session: Session, competitor: Competitor, sales: dict[int, int]) -> None:
    """Stores units sold in the last 30 days on every variant of this store."""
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
    days_left = round(quantity / daily, 1)
    target = daily * (LEAD_TIME_DAYS + SAFETY_DAYS)
    suggested = max(0, math.ceil(target - quantity))
    return days_left, suggested

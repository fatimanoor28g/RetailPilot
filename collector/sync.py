from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import Competitor, PriceSnapshot, Product, Variant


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
                )
            )
    return changes

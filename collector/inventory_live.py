from sqlalchemy import func, select
from sqlalchemy.orm import Session

from db.models import InventoryItemLink, InventoryLevel, PriceSnapshot


def _latest_snapshot(session: Session, variant_id: int):
    return session.scalar(
        select(PriceSnapshot)
        .where(PriceSnapshot.variant_id == variant_id)
        .order_by(PriceSnapshot.captured_at.desc(), PriceSnapshot.id.desc())
        .limit(1)
    )


def apply_inventory_level(session: Session, inventory_item_id, location_id, available) -> bool:
    """Stores one location's quantity, then sets the variant's total on its latest snapshot.

    Returns True when a variant was updated. Unknown items are ignored; the daily run covers them.
    """
    if not all(isinstance(v, int) for v in (inventory_item_id, location_id, available)):
        return False

    row = session.scalar(
        select(InventoryLevel).where(
            InventoryLevel.inventory_item_id == inventory_item_id,
            InventoryLevel.location_id == location_id,
        )
    )
    if row is None:
        session.add(InventoryLevel(
            inventory_item_id=inventory_item_id,
            location_id=location_id,
            available=available,
        ))
    else:
        row.available = available
    session.flush()

    link = session.scalar(select(InventoryItemLink).where(InventoryItemLink.inventory_item_id == inventory_item_id))
    if link is None:
        return False

    total = session.scalar(
        select(func.coalesce(func.sum(InventoryLevel.available), 0))
        .where(InventoryLevel.inventory_item_id == inventory_item_id)
    )
    snap = _latest_snapshot(session, link.variant_id)
    if snap is None:
        return False
    snap.quantity = int(total)
    session.flush()
    return True

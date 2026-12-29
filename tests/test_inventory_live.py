import os

os.environ.setdefault("DATABASE_URL", "sqlite://")

from datetime import datetime, timezone  # noqa: E402
from decimal import Decimal  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from collector.inventory_live import apply_inventory_level  # noqa: E402
from config import OWN_STORE_DOMAIN  # noqa: E402
from db.models import Base, Competitor, InventoryItemLink, PriceSnapshot, Product, Variant  # noqa: E402

ITEM = 555


@pytest.fixture
def session():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        own = Competitor(name="own", base_url=f"https://{OWN_STORE_DOMAIN}")
        s.add(own)
        s.flush()
        product = Product(competitor=own, shopify_product_id=1, handle="board", title="Board")
        s.add(product)
        s.flush()
        variant = Variant(product=product, shopify_variant_id=9001, title="9", units_sold_30d=0)
        s.add(variant)
        s.flush()
        s.add(InventoryItemLink(variant_id=variant.id, inventory_item_id=ITEM))
        s.add(PriceSnapshot(variant=variant, price=Decimal("10.00"), available=True, quantity=3,
                            captured_at=datetime.now(timezone.utc)))
        s.flush()
        yield s


def stock(session):
    return session.scalars(select(PriceSnapshot.quantity).order_by(PriceSnapshot.id.desc())).first()


def test_single_location_update_sets_quantity(session):
    assert apply_inventory_level(session, ITEM, 1, 5) is True
    assert stock(session) == 5


def test_two_locations_are_summed(session):
    apply_inventory_level(session, ITEM, 1, 5)
    apply_inventory_level(session, ITEM, 2, 2)
    assert stock(session) == 7


def test_same_location_overwrites_not_adds(session):
    apply_inventory_level(session, ITEM, 1, 5)
    apply_inventory_level(session, ITEM, 1, 1)
    assert stock(session) == 1


def test_unknown_inventory_item_is_ignored(session):
    assert apply_inventory_level(session, 999, 1, 4) is False
    assert stock(session) == 3


def test_bad_input_is_ignored(session):
    assert apply_inventory_level(session, ITEM, "x", 1) is False
    assert apply_inventory_level(session, ITEM, 1, None) is False
    assert stock(session) == 3

import os

os.environ.setdefault("DATABASE_URL", "sqlite://")

from datetime import datetime, timedelta, timezone  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from collector.sales_live import apply_order, refresh_units_sold  # noqa: E402
from config import OWN_STORE_DOMAIN  # noqa: E402
from db.models import Base, Competitor, OrderLine, Product, Variant  # noqa: E402

NOW = datetime.now(timezone.utc)
VARIANT = 5001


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
        s.add(Variant(product=product, shopify_variant_id=VARIANT, title="9", units_sold_30d=0))
        s.flush()
        yield s


def make_order(order_id, lines, created=None, cancelled=None):
    created = created or NOW
    return {
        "id": order_id,
        "created_at": created.isoformat().replace("+00:00", "Z"),
        "cancelled_at": cancelled.isoformat().replace("+00:00", "Z") if cancelled else None,
        "line_items": [{"id": order_id * 10 + i, "variant_id": VARIANT, "quantity": q}
                       for i, q in enumerate(lines)],
        "refunds": [],
    }


def record(session, payload):
    touched = apply_order(session, payload)
    refresh_units_sold(session, touched)
    session.commit()


def units(session):
    return session.scalar(select(Variant.units_sold_30d).where(Variant.shopify_variant_id == VARIANT))


def test_new_order_counts_toward_units(session):
    record(session, make_order(1, [2]))
    assert units(session) == 2


def test_update_replaces_quantity_without_double_counting(session):
    record(session, make_order(1, [2]))
    record(session, make_order(1, [5]))
    assert units(session) == 5


def test_cancelled_order_is_excluded(session):
    record(session, make_order(2, [3], cancelled=NOW))
    assert units(session) == 0


def test_old_order_is_excluded(session):
    record(session, make_order(3, [4], created=NOW - timedelta(days=45)))
    assert units(session) == 0


def test_removed_line_is_subtracted(session):
    record(session, make_order(4, [2, 3]))
    assert units(session) == 5
    record(session, make_order(4, [2]))
    assert units(session) == 2


def test_partial_refund_reduces_units(session):
    payload = make_order(6, [4])
    payload["refunds"] = [{"refund_line_items": [{"line_item_id": 60, "quantity": 1}]}]
    record(session, payload)
    assert units(session) == 3


def test_full_refund_brings_units_to_zero(session):
    payload = make_order(7, [2])
    payload["refunds"] = [{"refund_line_items": [{"line_item_id": 70, "quantity": 2}]}]
    record(session, payload)
    assert units(session) == 0


def test_only_ids_and_quantities_are_stored(session):
    record(session, {**make_order(5, [1]), "email": "customer@example.com", "customer": {"name": "X"}})
    row = session.scalars(select(OrderLine)).one()
    assert row.shopify_order_id == 5
    assert row.quantity == 1
    assert not hasattr(OrderLine, "email")
    assert not hasattr(OrderLine, "name")

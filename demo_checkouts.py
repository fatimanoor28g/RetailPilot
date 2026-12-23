from datetime import datetime, timezone
from decimal import Decimal

from db.models import AbandonedCheckout
from db.session import SessionLocal, init_db

init_db()
now = datetime.now(timezone.utc)
rows = [
    AbandonedCheckout(
        shopify_checkout_id=900000001,
        name="DEMO-1001",
        created_at=now,
        total=Decimal("749.95"),
        currency="PKR",
        items_summary="1 x The Hidden Snowboard",
        status="open",
        last_seen_at=now,
    ),
    AbandonedCheckout(
        shopify_checkout_id=900000002,
        name="DEMO-1002",
        created_at=now,
        total=Decimal("650.00"),
        currency="PKR",
        items_summary="1 x The Collection Snowboard: Hydrogen | 1 x The Hidden Snowboard",
        status="open",
        last_seen_at=now,
    ),
]
with SessionLocal() as session:
    session.add_all(rows)
    session.commit()
print("Demo checkouts added: DEMO-1001, DEMO-1002")

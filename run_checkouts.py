import os
import sys
from datetime import datetime, timezone
from decimal import Decimal

from dotenv import load_dotenv

load_dotenv()

from sqlalchemy import select

from checkout_mail import send_checkout_digest
from collector.checkouts import fetch_abandoned_checkouts
from db.models import AbandonedCheckout
from db.session import SessionLocal, init_db


def main() -> None:
    shop = os.environ.get("SHOPIFY_SHOP")
    client_id = os.environ.get("SHOPIFY_CLIENT_ID")
    client_secret = os.environ.get("SHOPIFY_CLIENT_SECRET")
    if not all([shop, client_id, client_secret]):
        print("Missing SHOPIFY_SHOP, SHOPIFY_CLIENT_ID or SHOPIFY_CLIENT_SECRET in .env")
        sys.exit(1)

    init_db()
    base_url = f"https://{shop}.myshopify.com"

    try:
        found = fetch_abandoned_checkouts(shop, client_id, client_secret)
    except Exception as exc:
        print(f"[ERROR] {base_url}: {exc}")
        sys.exit(1)

    now = datetime.now(timezone.utc)
    new_open = []
    with SessionLocal() as session:
        existing = {
            row.shopify_checkout_id: row
            for row in session.scalars(select(AbandonedCheckout)).all()
        }
        for item in found:
            row = existing.get(item["checkout_id"])
            if row is None:
                row = AbandonedCheckout(shopify_checkout_id=item["checkout_id"])
                session.add(row)
                if item["status"] == "open":
                    new_open.append(item)
            row.name = item["name"]
            row.created_at = datetime.fromisoformat(item["created_at"].replace("Z", "+00:00"))
            row.total = Decimal(str(item["total"]))
            row.currency = item["currency"]
            row.items_summary = item["items"]
            row.status = item["status"]
            row.last_seen_at = now
        session.commit()

    open_count = sum(1 for item in found if item["status"] == "open")
    print(f"{base_url}: {len(found)} checkout(s) in the last 7 days, {open_count} open, {len(new_open)} new")
    for item in new_open:
        print(f"  - {item['name']}: {item['total']} {item['currency']}, {item['items']}")

    try:
        if send_checkout_digest(new_open, base_url):
            print("Checkout email sent.")
    except Exception as exc:
        print(f"[WARNING] Checkout email could not be sent: {exc}")


if __name__ == "__main__":
    main()

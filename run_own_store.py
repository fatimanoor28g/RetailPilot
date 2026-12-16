import os
import sys

from dotenv import load_dotenv

load_dotenv()

from sqlalchemy import select

from collector.shopify_admin import fetch_all_products
from collector.sync import sync_competitor
from db.models import Competitor
from db.session import SessionLocal, init_db
from notifier import send_change_alert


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
        products = fetch_all_products(shop, client_id, client_secret)
    except Exception as exc:
        print(f"[ERROR] {base_url}: {exc}")
        sys.exit(1)

    with SessionLocal() as session:
        competitor = session.scalar(
            select(Competitor).where(Competitor.base_url == base_url)
        )
        if competitor is None:
            competitor = Competitor(name="RetailPilot (own store)", base_url=base_url)
            session.add(competitor)
            session.flush()

        changes = sync_competitor(session, competitor, products)
        session.commit()

    print(f"{base_url}: {len(products)} products checked, {len(changes)} change(s)")
    for c in changes:
        print(f"  - {c['product']} / {c['variant']}: {c['old']} -> {c['new']}")

    if changes:
        try:
            if send_change_alert(changes, base_url):
                print("Email alert sent.")
        except Exception as exc:
            print(f"[WARNING] Email alert could not be sent: {exc}")


if __name__ == "__main__":
    main()

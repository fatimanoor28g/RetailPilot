import os
import sys

from dotenv import load_dotenv

load_dotenv()

from sqlalchemy import select

from collector.shopify_admin import fetch_all_products, fetch_recent_sales
from collector.stock_sales import apply_sales, estimate_sales_from_stock_drops, reorder_suggestion
from collector.sync import find_low_stock, sync_competitor
from db.models import Competitor
from db.session import SessionLocal, init_db
from notifier import send_change_alert, send_low_stock_alert

REORDER_THRESHOLD = int(os.environ.get("REORDER_THRESHOLD", "5"))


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

    orders_sales = None
    try:
        orders_sales = fetch_recent_sales(shop, client_id, client_secret)
    except Exception as exc:
        print(f"[WARNING] Orders data not available, using stock-drop estimate: {exc}")

    with SessionLocal() as session:
        competitor = session.scalar(
            select(Competitor).where(Competitor.base_url == base_url)
        )
        if competitor is None:
            competitor = Competitor(name="RetailPilot (own store)", base_url=base_url)
            session.add(competitor)
            session.flush()

        low_stock = find_low_stock(session, competitor, products, REORDER_THRESHOLD)
        changes = sync_competitor(session, competitor, products)

        if orders_sales is not None:
            sales = orders_sales
            source = "orders"
        else:
            sales = estimate_sales_from_stock_drops(session, competitor)
            source = "stock drops"

        apply_sales(session, competitor, sales)
        session.commit()

    print(f"{base_url}: {len(products)} products checked, {len(changes)} change(s)")
    print(f"Sales source: {source}, {len(sales)} variant(s) with sales in the last 30 days")
    for c in changes:
        print(f"  - {c['product']} / {c['variant']}: {c['old']} -> {c['new']}")

    if changes:
        try:
            if send_change_alert(changes, base_url):
                print("Email alert sent.")
        except Exception as exc:
            print(f"[WARNING] Email alert could not be sent: {exc}")

    if low_stock:
        for item in low_stock:
            units = sales.get(item["shopify_variant_id"], 0)
            _, suggested = reorder_suggestion(item["quantity"], units)
            if suggested is None:
                item["note"] = "not enough sales data yet"
            else:
                item["note"] = f"suggested order: {suggested}"

        print(f"{len(low_stock)} variant(s) at or below {REORDER_THRESHOLD} units:")
        for item in low_stock:
            print(f"  - {item['product']} / {item['variant']}: {item['quantity']} left, {item['note']}")
        try:
            if send_low_stock_alert(low_stock, base_url, REORDER_THRESHOLD):
                print("Reorder alert sent.")
        except Exception as exc:
            print(f"[WARNING] Reorder alert could not be sent: {exc}")


if __name__ == "__main__":
    main()

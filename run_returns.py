import os
import sys

from dotenv import load_dotenv

load_dotenv()

from sqlalchemy import select

from collector.returns import fetch_return_requests
from db.models import ReturnSuggestion
from db.session import SessionLocal, init_db
from return_mail import send_return_digest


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
        requests_found = fetch_return_requests(shop, client_id, client_secret)
    except Exception as exc:
        print(f"[ERROR] {base_url}: {exc}")
        sys.exit(1)

    new_items = []
    with SessionLocal() as session:
        known = set(session.scalars(select(ReturnSuggestion.shopify_return_id)).all())
        for item in requests_found:
            if item["return_id"] in known:
                continue
            session.add(ReturnSuggestion(
                shopify_return_id=item["return_id"],
                return_name=item["return_name"],
                order_name=item["order_name"],
                recommendation=item["recommendation"],
                reason=item["reason"],
            ))
            new_items.append(item)
        session.commit()

    print(f"{base_url}: {len(requests_found)} open return request(s), {len(new_items)} new")
    for item in new_items:
        print(f"  - {item['return_name']} ({item['order_name']}): {item['recommendation']}, {item['reason']}")

    try:
        if send_return_digest(new_items, base_url):
            print("Return email sent.")
    except Exception as exc:
        print(f"[WARNING] Return email could not be sent: {exc}")


if __name__ == "__main__":
    main()

import os
import sys

from dotenv import load_dotenv

load_dotenv()

from collector.listing import fetch_listings, update_suggestions
from db.session import SessionLocal, init_db
from listing_mail import send_listing_email

LISTING_LIMIT = int(os.environ.get("LISTING_LIMIT", "5"))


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
        items = fetch_listings(shop, client_id, client_secret)
    except Exception as exc:
        print(f"[ERROR] {base_url}: {exc}")
        sys.exit(1)

    with SessionLocal() as session:
        ready, needs = update_suggestions(session, items, LISTING_LIMIT)
        session.commit()

    print(
        f"{base_url}: {len(items)} active product(s) checked, "
        f"{len(ready)} new suggestion(s), {len(needs)} need a description"
    )
    for r in ready:
        print(f"  - {r['current_title']} -> {r['title']}")
    for r in needs:
        print(f"  - {r['current_title']}: description missing")

    try:
        if send_listing_email(ready, needs, base_url):
            print("Listing email sent.")
    except Exception as exc:
        print(f"[WARNING] Listing email could not be sent: {exc}")


if __name__ == "__main__":
    main()

import os
import sys
import time

import requests
from dotenv import load_dotenv

load_dotenv()

from sqlalchemy import select  # noqa: E402

from collector.shopify_admin import (  # noqa: E402
    API_VERSION,
    PAGE_DELAY_SECONDS,
    TIMEOUT_SECONDS,
    _numeric_id,
    get_access_token,
)
from config import OWN_STORE_DOMAIN  # noqa: E402
from db.models import Competitor, InventoryItemLink, InventoryLevel, Product, Variant  # noqa: E402
from db.session import SessionLocal  # noqa: E402

PRODUCTS_QUERY = """
query Products($cursor: String) {
  products(first: 50, after: $cursor) {
    pageInfo { hasNextPage endCursor }
    nodes {
      variants(first: 50) {
        nodes {
          id
          inventoryItem {
            id
            inventoryLevels(first: 20) {
              nodes {
                location { id }
                quantities(names: ["available"]) { name quantity }
              }
            }
          }
        }
      }
    }
  }
}
"""


def _own_variant(session, shopify_variant_id: int):
    return session.scalar(
        select(Variant)
        .join(Product, Product.id == Variant.product_id)
        .join(Competitor, Competitor.id == Product.competitor_id)
        .where(Variant.shopify_variant_id == shopify_variant_id, Competitor.base_url == f"https://{OWN_STORE_DOMAIN}")
    )


def _upsert_level(session, inventory_item_id: int, location_id: int, available: int) -> None:
    row = session.scalar(
        select(InventoryLevel).where(
            InventoryLevel.inventory_item_id == inventory_item_id,
            InventoryLevel.location_id == location_id,
        )
    )
    if row is None:
        session.add(InventoryLevel(inventory_item_id=inventory_item_id, location_id=location_id, available=available))
    else:
        row.available = available


def main() -> None:
    shop = os.environ.get("SHOPIFY_SHOP")
    client_id = os.environ.get("SHOPIFY_CLIENT_ID")
    client_secret = os.environ.get("SHOPIFY_CLIENT_SECRET")
    if not all([shop, client_id, client_secret]):
        print("Missing SHOPIFY_SHOP, SHOPIFY_CLIENT_ID or SHOPIFY_CLIENT_SECRET")
        sys.exit(1)

    token = get_access_token(shop, client_id, client_secret)
    url = f"https://{shop}.myshopify.com/admin/api/{API_VERSION}/graphql.json"
    headers = {"X-Shopify-Access-Token": token, "Content-Type": "application/json"}

    links = 0
    levels = 0
    cursor = None
    with SessionLocal() as session:
        while True:
            r = requests.post(
                url,
                json={"query": PRODUCTS_QUERY, "variables": {"cursor": cursor}},
                headers=headers,
                timeout=TIMEOUT_SECONDS,
            )
            r.raise_for_status()
            body = r.json()
            if body.get("errors"):
                print(f"GraphQL error: {body['errors']}")
                sys.exit(1)
            page = body["data"]["products"]
            for product in page["nodes"]:
                for v in (product.get("variants") or {}).get("nodes", []):
                    variant = _own_variant(session, _numeric_id(v["id"]))
                    item = v.get("inventoryItem") or {}
                    if variant is None or not item.get("id"):
                        continue
                    item_id = _numeric_id(item["id"])
                    already = session.scalar(
                        select(InventoryItemLink.id).where(InventoryItemLink.variant_id == variant.id)
                    )
                    if already is None:
                        session.add(InventoryItemLink(variant_id=variant.id, inventory_item_id=item_id))
                        links += 1
                    for lvl in (item.get("inventoryLevels") or {}).get("nodes", []):
                        location = (lvl.get("location") or {}).get("id")
                        qty = 0
                        for q in lvl.get("quantities") or []:
                            if q.get("name") == "available":
                                qty = q.get("quantity") or 0
                        if location:
                            _upsert_level(session, item_id, _numeric_id(location), int(qty))
                            levels += 1
            if not page["pageInfo"]["hasNextPage"]:
                break
            cursor = page["pageInfo"]["endCursor"]
            time.sleep(PAGE_DELAY_SECONDS)
        session.commit()
    print(f"{links} inventory link(s) saved, {levels} location level(s) stored")


if __name__ == "__main__":
    main()

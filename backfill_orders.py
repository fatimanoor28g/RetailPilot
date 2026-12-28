import os
import sys
import time
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

load_dotenv()

from collector.sales_live import apply_order, refresh_units_sold  # noqa: E402
from collector.shopify_admin import (  # noqa: E402
    API_VERSION,
    PAGE_DELAY_SECONDS,
    TIMEOUT_SECONDS,
    _numeric_id,
    get_access_token,
)
from db.session import SessionLocal  # noqa: E402

ORDERS_QUERY = """
query Orders($cursor: String, $search: String) {
  orders(first: 50, after: $cursor, query: $search) {
    pageInfo { hasNextPage endCursor }
    nodes {
      id
      createdAt
      cancelledAt
      lineItems(first: 50) {
        nodes { id quantity variant { id } }
      }
      refunds {
        refundLineItems(first: 50) {
          nodes { quantity lineItem { id } }
        }
      }
    }
  }
}
"""


def _to_payload(node: dict) -> dict:
    lines = []
    for li in (node.get("lineItems") or {}).get("nodes", []):
        variant = li.get("variant") or {}
        lines.append({
            "id": _numeric_id(li["id"]),
            "quantity": li.get("quantity") or 0,
            "variant_id": _numeric_id(variant["id"]) if variant.get("id") else None,
        })

    refunds = []
    for refund in node.get("refunds") or []:
        items = []
        for rli in (refund.get("refundLineItems") or {}).get("nodes", []):
            line = rli.get("lineItem") or {}
            if line.get("id"):
                items.append({
                    "line_item_id": _numeric_id(line["id"]),
                    "quantity": rli.get("quantity") or 0,
                })
        refunds.append({"refund_line_items": items})

    return {
        "id": _numeric_id(node["id"]),
        "created_at": node.get("createdAt"),
        "cancelled_at": node.get("cancelledAt"),
        "line_items": lines,
        "refunds": refunds,
    }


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
    since = (datetime.now(timezone.utc) - timedelta(days=35)).strftime("%Y-%m-%d")
    search = f"created_at:>={since}"

    orders = 0
    touched: set[int] = set()
    cursor = None
    with SessionLocal() as session:
        while True:
            r = requests.post(
                url,
                json={"query": ORDERS_QUERY, "variables": {"cursor": cursor, "search": search}},
                headers=headers,
                timeout=TIMEOUT_SECONDS,
            )
            r.raise_for_status()
            body = r.json()
            if body.get("errors"):
                print(f"GraphQL error: {body['errors']}")
                sys.exit(1)
            page = body["data"]["orders"]
            for node in page["nodes"]:
                touched |= apply_order(session, _to_payload(node))
                orders += 1
            if not page["pageInfo"]["hasNextPage"]:
                break
            cursor = page["pageInfo"]["endCursor"]
            time.sleep(PAGE_DELAY_SECONDS)

        refreshed = refresh_units_sold(session, touched)
        session.commit()
    print(f"{orders} order(s) backfilled, {refreshed} variant(s) refreshed")


if __name__ == "__main__":
    main()

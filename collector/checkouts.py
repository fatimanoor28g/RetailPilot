import time
from datetime import datetime, timedelta, timezone

import requests

from collector.shopify_admin import (
    API_VERSION,
    PAGE_DELAY_SECONDS,
    TIMEOUT_SECONDS,
    _numeric_id,
    get_access_token,
)

LOOKBACK_DAYS = 7
MAX_ITEMS_TEXT = 480
EMPTY_ITEMS = "no items recorded"

CHECKOUTS_QUERY = """
query AbandonedCheckouts($cursor: String, $search: String) {
  abandonedCheckouts(first: 50, after: $cursor, query: $search) {
    pageInfo {
      hasNextPage
      endCursor
    }
    nodes {
      id
      name
      createdAt
      completedAt
      totalPriceSet {
        shopMoney {
          amount
          currencyCode
        }
      }
      lineItems(first: 20) {
        nodes {
          title
          quantity
        }
      }
    }
  }
}
"""


def summarize_items(line_items: list[dict]) -> str:
    """Items as 'qty x title' joined by ' | '. Customer data is never included."""
    parts = [f"{li.get('quantity') or 1} x {li.get('title') or 'item'}" for li in line_items]
    return (" | ".join(parts) or EMPTY_ITEMS)[:MAX_ITEMS_TEXT]


def fetch_abandoned_checkouts(shop: str, client_id: str, client_secret: str) -> list[dict]:
    """Returns checkouts created in the last 7 days. Each one is 'open' or 'recovered'."""
    token = get_access_token(shop, client_id, client_secret)
    url = f"https://{shop}.myshopify.com/admin/api/{API_VERSION}/graphql.json"
    headers = {"X-Shopify-Access-Token": token, "Content-Type": "application/json"}
    since = (datetime.now(timezone.utc) - timedelta(days=LOOKBACK_DAYS)).strftime("%Y-%m-%d")
    search = f"created_at:>={since}"

    results: list[dict] = []
    cursor = None
    while True:
        response = requests.post(
            url,
            json={"query": CHECKOUTS_QUERY, "variables": {"cursor": cursor, "search": search}},
            headers=headers,
            timeout=TIMEOUT_SECONDS,
        )
        if response.status_code == 429:
            raise RuntimeError("Shopify rate limit reached. Try again after a while.")
        response.raise_for_status()

        body = response.json()
        if body.get("errors"):
            raise RuntimeError(f"GraphQL error: {body['errors']}")

        page = body["data"]["abandonedCheckouts"]
        for node in page["nodes"]:
            money = (node.get("totalPriceSet") or {}).get("shopMoney") or {}
            results.append({
                "checkout_id": _numeric_id(node["id"]),
                "name": node["name"],
                "created_at": node["createdAt"],
                "total": money.get("amount") or "0",
                "currency": money.get("currencyCode") or "",
                "items": summarize_items((node.get("lineItems") or {}).get("nodes", [])),
                "status": "recovered" if node.get("completedAt") else "open",
            })

        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
        time.sleep(PAGE_DELAY_SECONDS)

    return results

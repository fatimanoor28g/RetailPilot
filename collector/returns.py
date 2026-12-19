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

RETURN_WINDOW_DAYS = 4
NON_RETURNABLE_TAGS = {"final-sale", "non-returnable"}
LOOKBACK_DAYS = 60

RETURN_REQUESTS_QUERY = """
query ReturnRequests($cursor: String, $search: String) {
  orders(first: 20, after: $cursor, query: $search) {
    pageInfo {
      hasNextPage
      endCursor
    }
    nodes {
      id
      name
      createdAt
      returns(first: 10) {
        nodes {
          id
          name
          status
          returnLineItems(first: 20) {
            nodes {
              ... on ReturnLineItem {
                quantity
                fulfillmentLineItem {
                  lineItem {
                    title
                    product {
                      isGiftCard
                      tags
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
  }
}
"""


def decide(order_created_at: str, return_line_items: list[dict], now: datetime) -> tuple[str, str]:
    """Our rules: gift cards and final-sale items are non-returnable; returns allowed for 4 days."""
    created = datetime.fromisoformat(order_created_at.replace("Z", "+00:00"))
    age_days = (now - created).total_seconds() / 86400

    titles = []
    blocked = []
    for item in return_line_items:
        line = (item.get("fulfillmentLineItem") or {}).get("lineItem") or {}
        title = line.get("title") or "Unknown item"
        product = line.get("product") or {}
        tags = {tag.lower() for tag in product.get("tags") or []}
        titles.append(title)
        if product.get("isGiftCard") or tags & NON_RETURNABLE_TAGS:
            blocked.append(title)

    if blocked:
        return "escalate", "Non-returnable item(s): " + ", ".join(blocked)
    if age_days > RETURN_WINDOW_DAYS:
        return "escalate", f"Ordered {age_days:.0f} days ago, outside the {RETURN_WINDOW_DAYS}-day window"
    items_text = ", ".join(titles) or "no items listed"
    return "approve", (
        f"Returning {items_text}. Ordered {age_days:.1f} days ago, "
        f"inside the {RETURN_WINDOW_DAYS}-day window, no non-returnable items"
    )


def fetch_return_requests(shop: str, client_id: str, client_secret: str) -> list[dict]:
    """Returns one entry per return that is waiting for the owner's decision."""
    token = get_access_token(shop, client_id, client_secret)
    url = f"https://{shop}.myshopify.com/admin/api/{API_VERSION}/graphql.json"
    headers = {"X-Shopify-Access-Token": token, "Content-Type": "application/json"}
    now = datetime.now(timezone.utc)
    since = (now - timedelta(days=LOOKBACK_DAYS)).strftime("%Y-%m-%d")
    search = f"created_at:>={since}"

    results: list[dict] = []
    cursor = None
    while True:
        response = requests.post(
            url,
            json={"query": RETURN_REQUESTS_QUERY, "variables": {"cursor": cursor, "search": search}},
            headers=headers,
            timeout=TIMEOUT_SECONDS,
        )
        if response.status_code == 429:
            raise RuntimeError("Shopify rate limit reached. Try again after a while.")
        response.raise_for_status()

        body = response.json()
        if body.get("errors"):
            raise RuntimeError(f"GraphQL error: {body['errors']}")

        page = body["data"]["orders"]
        for order in page["nodes"]:
            for ret in (order.get("returns") or {}).get("nodes", []):
                if ret.get("status") != "REQUESTED":
                    continue
                items = (ret.get("returnLineItems") or {}).get("nodes", [])
                recommendation, reason = decide(order["createdAt"], items, now)
                results.append({
                    "return_id": _numeric_id(ret["id"]),
                    "return_name": ret["name"],
                    "order_name": order["name"],
                    "recommendation": recommendation,
                    "reason": reason,
                })

        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
        time.sleep(PAGE_DELAY_SECONDS)

    return results

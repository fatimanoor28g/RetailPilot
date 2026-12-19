from datetime import datetime, timezone

import requests

from collector.shopify_admin import (
    API_VERSION,
    PAGE_DELAY_SECONDS,
    TIMEOUT_SECONDS,
    _numeric_id,
    get_access_token,
)
import time

RETURN_WINDOW_DAYS = 4
NON_RETURNABLE_TAGS = {"final-sale", "non-returnable"}

RETURN_REQUESTS_QUERY = """
query ReturnRequests($cursor: String) {
  orders(first: 20, after: $cursor, query: "return_status:RETURN_REQUESTED") {
    pageInfo {
      hasNextPage
      endCursor
    }
    nodes {
      id
      name
      createdAt
      lineItems(first: 20) {
        nodes {
          title
          product {
            isGiftCard
            tags
          }
        }
      }
      returns(first: 10) {
        nodes {
          id
          name
          status
        }
      }
    }
  }
}
"""


def decide(order: dict, now: datetime) -> tuple[str, str]:
    """Our rules: gift cards and final-sale items are non-returnable; returns allowed for 4 days."""
    created = datetime.fromisoformat(order["createdAt"].replace("Z", "+00:00"))
    age_days = (now - created).total_seconds() / 86400

    blocked = []
    for line in order["lineItems"]["nodes"]:
        product = line.get("product") or {}
        tags = {tag.lower() for tag in product.get("tags") or []}
        if product.get("isGiftCard") or tags & NON_RETURNABLE_TAGS:
            blocked.append(line["title"])
    if blocked:
        return "escalate", "Non-returnable item(s): " + ", ".join(blocked)
    if age_days > RETURN_WINDOW_DAYS:
        return "escalate", f"Ordered {age_days:.0f} days ago, outside the {RETURN_WINDOW_DAYS}-day window"
    return "approve", f"Ordered {age_days:.1f} days ago, inside the {RETURN_WINDOW_DAYS}-day window, no non-returnable items"


def fetch_return_requests(shop: str, client_id: str, client_secret: str) -> list[dict]:
    """Returns one entry per return that is waiting for the owner's decision."""
    token = get_access_token(shop, client_id, client_secret)
    url = f"https://{shop}.myshopify.com/admin/api/{API_VERSION}/graphql.json"
    headers = {"X-Shopify-Access-Token": token, "Content-Type": "application/json"}
    now = datetime.now(timezone.utc)

    results: list[dict] = []
    cursor = None
    while True:
        response = requests.post(
            url,
            json={"query": RETURN_REQUESTS_QUERY, "variables": {"cursor": cursor}},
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
            recommendation, reason = decide(order, now)
            for ret in (order.get("returns") or {}).get("nodes", []):
                if ret.get("status") != "REQUESTED":
                    continue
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

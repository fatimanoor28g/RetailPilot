import time

import requests

API_VERSION = "2026-10"
TIMEOUT_SECONDS = 30
PAGE_DELAY_SECONDS = 1
TOKEN_REFRESH_MARGIN_SECONDS = 300

_token_cache = {"value": None, "expires_at": 0.0}

PRODUCTS_QUERY = """
query Products($cursor: String) {
  products(first: 20, after: $cursor) {
    pageInfo {
      hasNextPage
      endCursor
    }
    nodes {
      id
      title
      handle
      isGiftCard
      variants(first: 20) {
        nodes {
          id
          title
          price
          compareAtPrice
          inventoryPolicy
          inventoryQuantity
          inventoryItem {
            tracked
          }
        }
      }
    }
  }
}
"""


def get_access_token(shop: str, client_id: str, client_secret: str) -> str:
    """Exchanges the app's client ID and secret for a 24-hour token, cached until near expiry."""
    now = time.time()
    if _token_cache["value"] and now < _token_cache["expires_at"] - TOKEN_REFRESH_MARGIN_SECONDS:
        return _token_cache["value"]

    response = requests.post(
        f"https://{shop}.myshopify.com/admin/oauth/access_token",
        data={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        },
        timeout=TIMEOUT_SECONDS,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Token request failed ({response.status_code}): {response.text}")

    body = response.json()
    _token_cache["value"] = body["access_token"]
    _token_cache["expires_at"] = now + int(body.get("expires_in", 86399))
    return _token_cache["value"]


def _numeric_id(gid: str) -> int:
    # Shopify IDs look like gid://shopify/Product/123. We store only the number.
    return int(gid.rsplit("/", 1)[-1])


def _to_feed_shape(node: dict) -> dict:
    """Converts a GraphQL product into the shape sync.py expects."""
    gift_card = bool(node.get("isGiftCard"))
    variants = []
    for v in node["variants"]["nodes"]:
        tracked = (v.get("inventoryItem") or {}).get("tracked", True)
        raw_qty = v.get("inventoryQuantity") or 0
        available = (not tracked) or v.get("inventoryPolicy") == "CONTINUE" or raw_qty > 0
        # Gift cards and untracked items are not physical stock, so they get no quantity.
        quantity = None if (gift_card or not tracked) else raw_qty
        variants.append({
            "id": _numeric_id(v["id"]),
            "title": v["title"],
            "price": v["price"],
            "compare_at_price": v.get("compareAtPrice"),
            "available": available,
            "quantity": quantity,
        })
    return {
        "id": _numeric_id(node["id"]),
        "title": node["title"],
        "handle": node["handle"],
        "variants": variants,
    }


def fetch_all_products(shop: str, client_id: str, client_secret: str) -> list[dict]:
    token = get_access_token(shop, client_id, client_secret)
    url = f"https://{shop}.myshopify.com/admin/api/{API_VERSION}/graphql.json"
    headers = {"X-Shopify-Access-Token": token, "Content-Type": "application/json"}

    products: list[dict] = []
    cursor = None
    while True:
        response = requests.post(
            url,
            json={"query": PRODUCTS_QUERY, "variables": {"cursor": cursor}},
            headers=headers,
            timeout=TIMEOUT_SECONDS,
        )
        if response.status_code == 429:
            raise RuntimeError("Shopify rate limit reached. Try again after a while.")
        response.raise_for_status()

        body = response.json()
        if body.get("errors"):
            raise RuntimeError(f"GraphQL error: {body['errors']}")

        page = body["data"]["products"]
        products.extend(_to_feed_shape(node) for node in page["nodes"])

        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
        time.sleep(PAGE_DELAY_SECONDS)

    return products

ORDERS_QUERY = """
query RecentOrders($cursor: String, $search: String) {
  orders(first: 10, after: $cursor, query: $search) {
    pageInfo {
      hasNextPage
      endCursor
    }
    nodes {
      cancelledAt
      lineItems(first: 20) {
        nodes {
          quantity
          variant {
            id
          }
        }
      }
    }
  }
}
"""


def fetch_recent_sales(shop: str, client_id: str, client_secret: str, days: int = 30) -> dict[int, int]:
    """Returns units sold per Shopify variant ID in the last `days` days. Cancelled orders are skipped."""
    from datetime import datetime, timedelta, timezone

    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    search = f"created_at:>={since}"
    token = get_access_token(shop, client_id, client_secret)
    url = f"https://{shop}.myshopify.com/admin/api/{API_VERSION}/graphql.json"
    headers = {"X-Shopify-Access-Token": token, "Content-Type": "application/json"}

    sales: dict[int, int] = {}
    cursor = None
    while True:
        response = requests.post(
            url,
            json={"query": ORDERS_QUERY, "variables": {"cursor": cursor, "search": search}},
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
            if order.get("cancelledAt"):
                continue
            for item in order["lineItems"]["nodes"]:
                variant = item.get("variant")
                if not variant:
                    continue
                variant_id = _numeric_id(variant["id"])
                sales[variant_id] = sales.get(variant_id, 0) + int(item["quantity"])

        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
        time.sleep(PAGE_DELAY_SECONDS)

    return sales

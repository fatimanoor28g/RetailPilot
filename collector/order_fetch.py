import os

import requests

from collector.shopify_admin import API_VERSION, TIMEOUT_SECONDS, _numeric_id, get_access_token

ORDER_QUERY = """
query Order($id: ID!) {
  order(id: $id) {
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
"""


def to_payload(node: dict) -> dict:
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
                items.append({"line_item_id": _numeric_id(line["id"]), "quantity": rli.get("quantity") or 0})
        refunds.append({"refund_line_items": items})
    return {
        "id": _numeric_id(node["id"]),
        "created_at": node.get("createdAt"),
        "cancelled_at": node.get("cancelledAt"),
        "line_items": lines,
        "refunds": refunds,
    }


def fetch_order_payload(order_id: int) -> dict | None:
    """Reads the order again from Shopify, so refunds are included even if the event did not carry them."""
    shop = os.environ.get("SHOPIFY_SHOP", "retailpilot")
    client_id = os.environ.get("SHOPIFY_CLIENT_ID")
    client_secret = os.environ.get("SHOPIFY_CLIENT_SECRET")
    if not client_id or not client_secret:
        print("Order refetch skipped: SHOPIFY_CLIENT_ID or SHOPIFY_CLIENT_SECRET is missing")
        return None
    token = get_access_token(shop, client_id, client_secret)
    url = f"https://{shop}.myshopify.com/admin/api/{API_VERSION}/graphql.json"
    headers = {"X-Shopify-Access-Token": token, "Content-Type": "application/json"}
    r = requests.post(
        url,
        json={"query": ORDER_QUERY, "variables": {"id": f"gid://shopify/Order/{order_id}"}},
        headers=headers,
        timeout=TIMEOUT_SECONDS,
    )
    r.raise_for_status()
    body = r.json()
    node = (body.get("data") or {}).get("order")
    if body.get("errors") or not node:
        print(f"Order refetch returned no order for {order_id}: {body.get('errors')}")
        return None
    return to_payload(node)

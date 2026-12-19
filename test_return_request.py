import os
import sys
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

load_dotenv()

from collector.shopify_admin import API_VERSION, TIMEOUT_SECONDS, get_access_token

ORDER_NAME = "#1003"
PRODUCT_TITLE = "The Hidden Snowboard"
NOTE = "Test return for RetailPilot app. Not a real customer request."

ORDERS_QUERY = """
query Orders($search: String) {
  orders(first: 50, query: $search) {
    nodes {
      id
      name
    }
  }
}
"""

RETURNABLE_QUERY = """
query Returnable($orderId: ID!) {
  returnableFulfillments(orderId: $orderId, first: 10) {
    edges {
      node {
        returnableFulfillmentLineItems(first: 20) {
          edges {
            node {
              fulfillmentLineItem {
                id
                lineItem {
                  title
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

REQUEST_MUTATION = """
mutation RequestReturn($input: ReturnRequestInput!) {
  returnRequest(input: $input) {
    return {
      id
      name
      status
    }
    userErrors {
      field
      message
    }
  }
}
"""


def graphql(url: str, headers: dict, query: str, variables: dict) -> dict:
    response = requests.post(
        url,
        json={"query": query, "variables": variables},
        headers=headers,
        timeout=TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    body = response.json()
    if body.get("errors"):
        raise RuntimeError(f"GraphQL error: {body['errors']}")
    return body["data"]


def main() -> None:
    shop = os.environ.get("SHOPIFY_SHOP")
    client_id = os.environ.get("SHOPIFY_CLIENT_ID")
    client_secret = os.environ.get("SHOPIFY_CLIENT_SECRET")
    if not all([shop, client_id, client_secret]):
        print("Missing SHOPIFY_SHOP, SHOPIFY_CLIENT_ID or SHOPIFY_CLIENT_SECRET in .env")
        sys.exit(1)

    token = get_access_token(shop, client_id, client_secret)
    url = f"https://{shop}.myshopify.com/admin/api/{API_VERSION}/graphql.json"
    headers = {"X-Shopify-Access-Token": token, "Content-Type": "application/json"}

    since = (datetime.now(timezone.utc) - timedelta(days=60)).strftime("%Y-%m-%d")
    data = graphql(url, headers, ORDERS_QUERY, {"search": f"created_at:>={since}"})
    order = next((o for o in data["orders"]["nodes"] if o["name"] == ORDER_NAME), None)
    if order is None:
        print(f"Order {ORDER_NAME} not found")
        sys.exit(1)

    data = graphql(url, headers, RETURNABLE_QUERY, {"orderId": order["id"]})
    fulfillment_line_item_id = None
    for edge in data["returnableFulfillments"]["edges"]:
        for item in edge["node"]["returnableFulfillmentLineItems"]["edges"]:
            line = item["node"]["fulfillmentLineItem"]
            if line["lineItem"]["title"] == PRODUCT_TITLE:
                fulfillment_line_item_id = line["id"]
    if fulfillment_line_item_id is None:
        print(f"No returnable {PRODUCT_TITLE} found in {ORDER_NAME}")
        sys.exit(1)

    variables = {
        "input": {
            "orderId": order["id"],
            "returnLineItems": [{
                "fulfillmentLineItemId": fulfillment_line_item_id,
                "quantity": 1,
            }],
        }
    }
    result = graphql(url, headers, REQUEST_MUTATION, variables)["returnRequest"]
    if result["userErrors"]:
        print(f"Shopify refused the return: {result['userErrors']}")
        sys.exit(1)

    ret = result["return"]
    print(f"Return {ret['name']} created with status {ret['status']}")


if __name__ == "__main__":
    main()

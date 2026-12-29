import os

import requests
from dotenv import load_dotenv

load_dotenv()

from collector.shopify_admin import API_VERSION, TIMEOUT_SECONDS, get_access_token  # noqa: E402

ORDER_ID = 19340231934230

QUERY = """
query Order($id: ID!) {
  order(id: $id) {
    name
    lineItems(first: 20) { nodes { id title quantity } }
    refunds {
      id
      refundLineItems(first: 20) { nodes { quantity lineItem { id title } } }
    }
  }
}
"""

shop = os.environ["SHOPIFY_SHOP"]
token = get_access_token(shop, os.environ["SHOPIFY_CLIENT_ID"], os.environ["SHOPIFY_CLIENT_SECRET"])
url = f"https://{shop}.myshopify.com/admin/api/{API_VERSION}/graphql.json"
r = requests.post(
    url,
    json={"query": QUERY, "variables": {"id": f"gid://shopify/Order/{ORDER_ID}"}},
    headers={"X-Shopify-Access-Token": token},
    timeout=TIMEOUT_SECONDS,
)
print(r.json())

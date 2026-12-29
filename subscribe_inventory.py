import os
import sys

import requests
from dotenv import load_dotenv

load_dotenv()

from collector.shopify_admin import API_VERSION, TIMEOUT_SECONDS, get_access_token  # noqa: E402

CALLBACK_URL = os.environ.get("WEBHOOK_CALLBACK_URL", "https://retail-pilot-swart.vercel.app/api/webhooks/shopify")

MUTATION = """
mutation Subscribe($topic: WebhookSubscriptionTopic!, $sub: WebhookSubscriptionInput!) {
  webhookSubscriptionCreate(topic: $topic, webhookSubscription: $sub) {
    webhookSubscription { id topic }
    userErrors { field message }
  }
}
"""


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
    variables = {"topic": "INVENTORY_LEVELS_UPDATE", "sub": {"callbackUrl": CALLBACK_URL, "format": "JSON"}}
    r = requests.post(url, json={"query": MUTATION, "variables": variables}, headers=headers, timeout=TIMEOUT_SECONDS)
    body = r.json()
    if body.get("errors"):
        print(f"GraphQL error: {body['errors']}")
        return
    result = body["data"]["webhookSubscriptionCreate"]
    if result["userErrors"]:
        print(f"INVENTORY_LEVELS_UPDATE: {result['userErrors']}")
        return
    print(f"INVENTORY_LEVELS_UPDATE: subscribed ({result['webhookSubscription']['id']})")


if __name__ == "__main__":
    main()

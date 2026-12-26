import os
import sys

import requests
from dotenv import load_dotenv

load_dotenv()

from collector.shopify_admin import API_VERSION, TIMEOUT_SECONDS, get_access_token  # noqa: E402

CALLBACK_URL = os.environ.get("WEBHOOK_CALLBACK_URL", "https://retail-pilot-swart.vercel.app/api/webhooks/shopify")
TOPICS = ["ORDERS_CREATE", "ORDERS_UPDATED", "CHECKOUTS_UPDATE"]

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

    for topic in TOPICS:
        variables = {"topic": topic, "sub": {"callbackUrl": CALLBACK_URL, "format": "JSON"}}
        r = requests.post(url, json={"query": MUTATION, "variables": variables},
                          headers=headers, timeout=TIMEOUT_SECONDS)
        body = r.json()
        if body.get("errors"):
            print(f"{topic}: GraphQL error: {body['errors']}")
            continue
        result = body["data"]["webhookSubscriptionCreate"]
        if result["userErrors"]:
            print(f"{topic}: {result['userErrors']}")
            continue
        print(f"{topic}: subscribed ({result['webhookSubscription']['id']})")


if __name__ == "__main__":
    main()

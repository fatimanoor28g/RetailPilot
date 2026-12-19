import hashlib
import json
import os
import time
from datetime import datetime, timezone

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from collector.shopify_admin import (
    API_VERSION,
    PAGE_DELAY_SECONDS,
    TIMEOUT_SECONDS,
    _numeric_id,
    get_access_token,
)
from db.models import ListingSuggestion

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
DESCRIPTION_INPUT_LIMIT = 1500

LISTINGS_QUERY = """
query Listings($cursor: String) {
  products(first: 20, after: $cursor) {
    pageInfo {
      hasNextPage
      endCursor
    }
    nodes {
      id
      title
      handle
      productType
      description
      status
      isGiftCard
    }
  }
}
"""


def fetch_listings(shop: str, client_id: str, client_secret: str) -> list[dict]:
    """Returns active, non-gift-card products with their title and description."""
    token = get_access_token(shop, client_id, client_secret)
    url = f"https://{shop}.myshopify.com/admin/api/{API_VERSION}/graphql.json"
    headers = {"X-Shopify-Access-Token": token, "Content-Type": "application/json"}

    items: list[dict] = []
    cursor = None
    while True:
        response = requests.post(
            url,
            json={"query": LISTINGS_QUERY, "variables": {"cursor": cursor}},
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
        for node in page["nodes"]:
            if node.get("status") != "ACTIVE" or node.get("isGiftCard"):
                continue
            items.append({
                "shopify_product_id": _numeric_id(node["id"]),
                "handle": node["handle"],
                "title": node["title"],
                "product_type": node.get("productType") or "",
                "description": (node.get("description") or "").strip(),
            })

        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
        time.sleep(PAGE_DELAY_SECONDS)

    return items


def source_hash(item: dict) -> str:
    raw = f"{item['title']}\n{item['description']}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def build_prompt(item: dict) -> str:
    description = item["description"][:DESCRIPTION_INPUT_LIMIT] or "(no description)"
    return (
        "You improve product listings for a small online store.\n"
        "Return JSON only, with exactly these keys:\n"
        '"title": a clear product title, at most 70 characters, no all caps, no emoji.\n'
        '"description": 2 or 3 short plain-text sentences, at most 160 characters, no HTML.\n'
        '"notes": one short sentence explaining the main improvement.\n'
        "Use only facts that already appear in the original title or description. "
        "Do not invent materials, sizes, prices, warranties, or claims.\n\n"
        f"Product type: {item['product_type'] or 'unknown'}\n"
        f"Current title: {item['title']}\n"
        f"Current description: {description}\n"
    )


def call_gemini(prompt: str) -> dict:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")

    response = requests.post(
        GEMINI_URL,
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        json={
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        },
        timeout=60,
    )
    response.raise_for_status()

    parts = response.json()["candidates"][0]["content"]["parts"]
    text = "".join(p.get("text", "") for p in parts).strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    return json.loads(text)


def generate_suggestion(item: dict) -> dict:
    data = call_gemini(build_prompt(item))
    title = str(data.get("title", "")).strip()[:70]
    description = str(data.get("description", "")).strip()[:160]
    notes = str(data.get("notes", "")).strip()[:500]
    if not title or not description:
        raise RuntimeError("Gemini returned an empty title or description")
    return {"title": title, "description": description, "notes": notes}


def update_suggestions(session: Session, items: list[dict], limit: int) -> list[dict]:
    """Generates suggestions for new or changed products, up to `limit` per run."""
    existing = {row.shopify_product_id: row for row in session.scalars(select(ListingSuggestion))}

    pending = []
    for item in items:
        row = existing.get(item["shopify_product_id"])
        if row is None or row.source_hash != source_hash(item):
            pending.append((item, row))
    pending.sort(key=lambda pair: pair[1] is not None)  # brand new products first
    pending = pending[:limit]

    results = []
    for item, row in pending:
        try:
            suggestion = generate_suggestion(item)
        except Exception as exc:
            print(f"[WARNING] Listing suggestion failed for {item['title']}: {exc}")
            continue

        if row is None:
            row = ListingSuggestion(shopify_product_id=item["shopify_product_id"])
            session.add(row)
        row.handle = item["handle"]
        row.current_title = item["title"]
        row.suggested_title = suggestion["title"]
        row.suggested_description = suggestion["description"]
        row.notes = suggestion["notes"]
        row.source_hash = source_hash(item)
        row.created_at = datetime.now(timezone.utc)

        results.append({
            "current_title": item["title"],
            "title": suggestion["title"],
            "description": suggestion["description"],
            "notes": suggestion["notes"],
        })
    return results

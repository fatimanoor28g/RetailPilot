import hashlib
import json
import os
import re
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
GEMINI_TIMEOUT_SECONDS = 90
GEMINI_ATTEMPTS = 3
GEMINI_WAITS_SECONDS = [10, 30]  # wait before the 2nd and 3rd attempt
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
DESCRIPTION_INPUT_LIMIT = 1500
MIN_DESCRIPTION_CHARS = 30
STATUS_WORDS = re.compile(
    r"\b(out of stock|sold out|in stock|on sale|sale|discount)\b", re.IGNORECASE
)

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
      variants(first: 20) {
        nodes {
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


def _facts(variants: list[dict]) -> dict:
    """Stock and sale status from Shopify. Shown to the owner; the AI never writes these."""
    in_stock = False
    sale = None
    for v in variants:
        tracked = (v.get("inventoryItem") or {}).get("tracked", True)
        quantity = v.get("inventoryQuantity") or 0
        if (not tracked) or v.get("inventoryPolicy") == "CONTINUE" or quantity > 0:
            in_stock = True
        price, compare = v.get("price"), v.get("compareAtPrice")
        if sale is None and price and compare and float(compare) > float(price):
            sale = (price, compare)
    return {
        "in_stock": in_stock,
        "on_sale": sale is not None,
        "sale_price": sale[0] if sale else None,
        "sale_was": sale[1] if sale else None,
    }


def status_text(facts: dict) -> tuple[str, str]:
    stock = "in stock" if facts["in_stock"] else "out of stock"
    if facts["on_sale"]:
        return stock, f"on sale (was {facts['sale_was']}, now {facts['sale_price']})"
    return stock, "not on sale"


def fetch_listings(shop: str, client_id: str, client_secret: str) -> list[dict]:
    """Returns active, non-gift-card products with title, description and stock/sale facts."""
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
                "facts": _facts(node["variants"]["nodes"]),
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
    stock, sale = status_text(item["facts"])
    description = item["description"][:DESCRIPTION_INPUT_LIMIT]
    return (
        "You improve product listings for a small online store.\n"
        "Return JSON only, with exactly these keys:\n"
        '"title": a clear product title, at most 70 characters, no all caps, no emoji.\n'
        '"description": 2 or 3 short plain-text sentences, at most 160 characters, no HTML.\n'
        '"notes": one short sentence explaining the main improvement.\n\n'
        "Rules:\n"
        "- Use only facts that already appear in the original title or description. "
        "Do not invent materials, sizes, prices, warranties, or claims.\n"
        "- Keep the product name from the original title.\n"
        "- Remove stock or sale words from the title, such as 'Out of Stock', 'Sold Out', "
        "'In Stock', 'Sale' or 'Discount'.\n"
        "- Never mention stock or sale status in the title or the description.\n\n"
        f"Product type: {item['product_type'] or 'unknown'}\n"
        f"Current title: {item['title']}\n"
        f"Current description: {description}\n"
        f"Status for context only, do not write it in the listing: stock is {stock}; {sale}.\n"
    )


def _post_with_retry(url: str, headers: dict, body: dict) -> requests.Response:
    last_error = None
    for attempt in range(1, GEMINI_ATTEMPTS + 1):
        try:
            response = requests.post(url, headers=headers, json=body, timeout=GEMINI_TIMEOUT_SECONDS)
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_error = exc
        else:
            if response.status_code not in RETRYABLE_STATUS:
                response.raise_for_status()
                return response
            last_error = RuntimeError(f"HTTP {response.status_code}")
        if attempt < GEMINI_ATTEMPTS:
            time.sleep(GEMINI_WAITS_SECONDS[attempt - 1])
    raise RuntimeError(f"Gemini did not answer after {GEMINI_ATTEMPTS} attempts: {last_error}")


def call_gemini(prompt: str) -> dict:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")

    response = _post_with_retry(
        GEMINI_URL,
        {"x-goog-api-key": api_key, "Content-Type": "application/json"},
        {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        },
    )
    parts = response.json()["candidates"][0]["content"]["parts"]
    text = "".join(p.get("text", "") for p in parts).strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    return json.loads(text)


def _clean(text: str) -> str:
    """Removes any stock or sale words the AI still included."""
    text = STATUS_WORDS.sub("", text)
    return re.sub(r"\s{2,}", " ", text).strip(" -|,")


def generate_suggestion(item: dict) -> dict:
    data = call_gemini(build_prompt(item))
    title = _clean(str(data.get("title", "")).strip())[:70]
    description = _clean(str(data.get("description", "")).strip())[:160]
    notes = str(data.get("notes", "")).strip()[:500]
    if not title or not description:
        raise RuntimeError("Gemini returned an empty title or description")
    return {"title": title, "description": description, "notes": notes}


def _save(session: Session, item: dict, row, entry: dict) -> None:
    if row is None:
        row = ListingSuggestion(shopify_product_id=item["shopify_product_id"])
        session.add(row)
    row.handle = item["handle"]
    row.current_title = item["title"]
    row.suggested_title = entry["title"]
    row.suggested_description = entry["description"]
    row.notes = entry["notes"]
    row.source_hash = source_hash(item)
    row.created_at = datetime.now(timezone.utc)


def update_suggestions(session: Session, items: list[dict], limit: int) -> tuple[list[dict], list[dict]]:
    """Returns (ready, needs_description). At most `limit` Gemini calls are made per run."""
    existing = {row.shopify_product_id: row for row in session.scalars(select(ListingSuggestion))}

    pending = []
    for item in items:
        row = existing.get(item["shopify_product_id"])
        if row is None or row.source_hash != source_hash(item):
            pending.append((item, row))
    pending.sort(key=lambda pair: pair[1] is not None)  # brand-new products first

    ready: list[dict] = []
    needs: list[dict] = []
    ai_calls = 0
    for item, row in pending:
        if len(item["description"]) < MIN_DESCRIPTION_CHARS:
            entry = {
                "current_title": item["title"],
                "title": item["title"],
                "description": "",
                "notes": "Description is missing. Add one in Shopify first.",
                "facts": item["facts"],
                "needs_description": True,
            }
            _save(session, item, row, entry)
            needs.append(entry)
            continue

        if ai_calls >= limit:
            continue
        ai_calls += 1
        try:
            suggestion = generate_suggestion(item)
        except Exception as exc:
            print(f"[WARNING] Listing suggestion failed for {item['title']}: {exc}")
            continue

        entry = {
            "current_title": item["title"],
            "title": suggestion["title"],
            "description": suggestion["description"],
            "notes": suggestion["notes"],
            "facts": item["facts"],
            "needs_description": False,
        }
        _save(session, item, row, entry)
        ready.append(entry)
    return ready, needs

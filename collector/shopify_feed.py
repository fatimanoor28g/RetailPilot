import time

import requests

HEADERS = {"User-Agent": "RetailPilot-PriceIntelligence/0.1"}
PAGE_LIMIT = 250
MAX_PAGES = 20
TIMEOUT_SECONDS = 20
PAGE_DELAY_SECONDS = 2
MAX_RETRIES = 3


def _wait_seconds(response: requests.Response, attempt: int) -> int:
    value = response.headers.get("Retry-After", "")
    return int(value) if value.isdigit() else 60 * attempt


def _get_with_retry(url: str, params: dict) -> requests.Response:
    for attempt in range(1, MAX_RETRIES + 1):
        response = requests.get(
            url, params=params, headers=HEADERS, timeout=TIMEOUT_SECONDS
        )
        if response.status_code != 429:
            response.raise_for_status()
            return response
        wait = _wait_seconds(response, attempt)
        print(f"  429 Too Many Requests: {wait} second wait (try {attempt}/{MAX_RETRIES})")
        time.sleep(wait)
    raise RuntimeError("The store kept returning 429 Too Many Requests. Try again after a while.")


def fetch_all_products(base_url: str) -> list[dict]:
    """Reads a store's public /products.json feed, page by page, politely."""
    products: list[dict] = []
    for page in range(1, MAX_PAGES + 1):
        response = _get_with_retry(
            f"{base_url}/products.json", {"limit": PAGE_LIMIT, "page": page}
        )
        batch = response.json().get("products", [])
        products.extend(batch)
        if len(batch) < PAGE_LIMIT:
            break
        time.sleep(PAGE_DELAY_SECONDS)
    return products

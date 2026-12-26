"""Store settings. Read from environment variables, so a new store needs no code edits."""
import os

SHOPIFY_SHOP = os.environ.get("SHOPIFY_SHOP", "retailpilot")
OWN_STORE_DOMAIN = f"{SHOPIFY_SHOP}.myshopify.com"
OWN_STORE_NAME = os.environ.get("OWN_STORE_NAME", "RetailPilot (own store)")
REORDER_THRESHOLD = int(os.environ.get("REORDER_THRESHOLD", "5"))

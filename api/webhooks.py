import base64
import hashlib
import hmac
import os

from fastapi import APIRouter, Header, HTTPException, Request

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


def verify_shopify_hmac(body: bytes, header: str | None, secret: str) -> bool:
    """Shopify signs each webhook body with the app secret, sent as base64 HMAC-SHA256."""
    if not header or not secret:
        return False
    digest = hmac.new(secret.encode(), body, hashlib.sha256).digest()
    expected = base64.b64encode(digest).decode()
    return hmac.compare_digest(expected, header)


@router.post("/shopify")
async def shopify_webhook(
    request: Request,
    x_shopify_hmac_sha256: str | None = Header(default=None),
    x_shopify_topic: str | None = Header(default=None),
):
    secret = os.environ.get("SHOPIFY_CLIENT_SECRET", "")
    body = await request.body()
    if not verify_shopify_hmac(body, x_shopify_hmac_sha256, secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    # Verified. Processing into the database is added in the next step.
    return {"received": True, "topic": x_shopify_topic}

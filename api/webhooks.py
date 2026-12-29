import base64
import hashlib
import hmac
import json
import os

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.deps import get_session
from collector.inventory_live import apply_inventory_level
from collector.order_fetch import fetch_order_payload
from collector.sales_live import apply_order, refresh_units_sold
from config import OWN_STORE_DOMAIN
from db.models import WebhookEvent

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])

ORDER_TOPICS = {"orders/create", "orders/updated"}
INVENTORY_TOPIC = "inventory_levels/update"


def verify_shopify_hmac(body: bytes, header: str | None, secret: str) -> bool:
    """Shopify signs the raw body with the app's client secret (base64 HMAC-SHA256)."""
    if not header or not secret:
        return False
    digest = hmac.new(secret.encode(), body, hashlib.sha256).digest()
    expected = base64.b64encode(digest).decode()
    return hmac.compare_digest(expected, header)


def _load(body: bytes) -> dict:
    """The payload is read in memory only. Just the fields we need are saved."""
    try:
        value = json.loads(body)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


@router.post("/shopify")
async def shopify_webhook(
    request: Request,
    session: Session = Depends(get_session),
    x_shopify_hmac_sha256: str | None = Header(default=None),
    x_shopify_topic: str | None = Header(default=None),
    x_shopify_shop_domain: str | None = Header(default=None),
    x_shopify_event_id: str | None = Header(default=None),
    x_shopify_webhook_id: str | None = Header(default=None),
):
    secret = os.environ.get("SHOPIFY_CLIENT_SECRET", "")
    body = await request.body()
    if not verify_shopify_hmac(body, x_shopify_hmac_sha256, secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    if x_shopify_shop_domain != OWN_STORE_DOMAIN:
        raise HTTPException(status_code=403, detail="Webhook is not for this store")

    event_id = x_shopify_event_id or x_shopify_webhook_id or hashlib.sha256(body).hexdigest()
    topic = (x_shopify_topic or "unknown")[:80]
    payload = _load(body)

    duplicate = session.scalar(select(WebhookEvent.id).where(WebhookEvent.event_id == event_id)) is not None
    if not duplicate:
        resource_id = payload.get("id") if isinstance(payload.get("id"), int) else None
        if topic == INVENTORY_TOPIC:
            resource_id = payload.get("inventory_item_id") if isinstance(payload.get("inventory_item_id"), int) else None
        session.add(WebhookEvent(
            event_id=event_id,
            topic=topic,
            shop_domain=OWN_STORE_DOMAIN,
            resource_id=resource_id,
        ))
        if topic in ORDER_TOPICS and resource_id is not None:
            fresh = fetch_order_payload(resource_id)
            touched = apply_order(session, fresh or payload)
            refresh_units_sold(session, touched)
        elif topic == INVENTORY_TOPIC:
            apply_inventory_level(
                session,
                payload.get("inventory_item_id"),
                payload.get("location_id"),
                payload.get("available"),
            )
        session.commit()
    return {"received": True, "topic": topic, "duplicate": duplicate}

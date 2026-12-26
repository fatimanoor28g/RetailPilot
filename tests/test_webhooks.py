import base64
import hashlib
import hmac
import json
import os

os.environ.setdefault("DATABASE_URL", "sqlite://")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

SECRET = "test-secret"
client = TestClient(app)


def sign(body: bytes, secret: str = SECRET) -> str:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


@pytest.fixture(autouse=True)
def secret_env(monkeypatch):
    monkeypatch.setenv("SHOPIFY_CLIENT_SECRET", SECRET)


def test_unsigned_request_is_rejected():
    r = client.post("/api/webhooks/shopify", content=b"{}")
    assert r.status_code == 401


def test_wrong_signature_is_rejected():
    body = b'{"id": 1}'
    r = client.post("/api/webhooks/shopify", content=body,
                    headers={"X-Shopify-Hmac-Sha256": sign(body, "other-secret")})
    assert r.status_code == 401


def test_valid_signature_is_accepted():
    body = json.dumps({"id": 1}).encode()
    r = client.post("/api/webhooks/shopify", content=body,
                    headers={"X-Shopify-Hmac-Sha256": sign(body), "X-Shopify-Topic": "orders/create"})
    assert r.status_code == 200
    assert r.json() == {"received": True, "topic": "orders/create"}


def test_missing_secret_rejects_everything(monkeypatch):
    monkeypatch.delenv("SHOPIFY_CLIENT_SECRET", raising=False)
    body = b"{}"
    r = client.post("/api/webhooks/shopify", content=body,
                    headers={"X-Shopify-Hmac-Sha256": sign(body)})
    assert r.status_code == 401

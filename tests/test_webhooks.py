import base64
import hashlib
import hmac
import json
import os

os.environ.setdefault("DATABASE_URL", "sqlite://")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, func, select  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from api.deps import get_session  # noqa: E402
from api.main import app  # noqa: E402
from config import OWN_STORE_DOMAIN  # noqa: E402
from db.models import Base, WebhookEvent  # noqa: E402

SECRET = "test-secret"
URL = "/api/webhooks/shopify"


def sign(body: bytes, secret: str = SECRET) -> str:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


def headers(body: bytes, *, secret=SECRET, shop=OWN_STORE_DOMAIN, event="evt-1", topic="orders/create"):
    return {
        "X-Shopify-Hmac-Sha256": sign(body, secret),
        "X-Shopify-Shop-Domain": shop,
        "X-Shopify-Event-Id": event,
        "X-Shopify-Topic": topic,
    }


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("SHOPIFY_CLIENT_SECRET", SECRET)
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    make_session = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with make_session() as session:
            yield session

    app.dependency_overrides[get_session] = override
    yield TestClient(app), make_session
    app.dependency_overrides.clear()


def test_unsigned_is_rejected(env):
    client, _ = env
    assert client.post(URL, content=b"{}").status_code == 401


def test_wrong_secret_is_rejected(env):
    client, _ = env
    body = b'{"id": 1}'
    assert client.post(URL, content=body, headers=headers(body, secret="other")).status_code == 401


def test_other_store_is_rejected(env):
    client, _ = env
    body = b'{"id": 1}'
    r = client.post(URL, content=body, headers=headers(body, shop="someone-else.myshopify.com"))
    assert r.status_code == 403


def test_valid_event_is_stored_without_customer_data(env):
    client, make_session = env
    body = json.dumps({"id": 4501, "email": "customer@example.com"}).encode()
    r = client.post(URL, content=body, headers=headers(body))
    assert r.status_code == 200
    assert r.json()["duplicate"] is False
    with make_session() as s:
        row = s.scalars(select(WebhookEvent)).one()
        assert row.topic == "orders/create"
        assert row.resource_id == 4501
        assert row.shop_domain == OWN_STORE_DOMAIN
    assert not hasattr(WebhookEvent, "email")


def test_same_event_twice_is_stored_once(env):
    client, make_session = env
    body = b'{"id": 7}'
    client.post(URL, content=body, headers=headers(body, event="evt-dup"))
    r = client.post(URL, content=body, headers=headers(body, event="evt-dup"))
    assert r.json()["duplicate"] is True
    with make_session() as s:
        assert s.scalar(select(func.count()).select_from(WebhookEvent)) == 1


def test_missing_secret_rejects_everything(env, monkeypatch):
    client, _ = env
    monkeypatch.delenv("SHOPIFY_CLIENT_SECRET", raising=False)
    body = b"{}"
    assert client.post(URL, content=body, headers=headers(body)).status_code == 401

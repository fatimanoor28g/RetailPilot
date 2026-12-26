import os

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["API_TOKEN"] = "test-token"
os.environ.pop("SHOPIFY_SHOP", None)

from datetime import datetime, timedelta, timezone  # noqa: E402
from decimal import Decimal  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from api.deps import get_session  # noqa: E402
from api.main import app  # noqa: E402
from db.models import (  # noqa: E402
    AbandonedCheckout,
    Base,
    Competitor,
    ListingSuggestion,
    PriceSnapshot,
    Product,
    ReturnSuggestion,
    Shop,
    Variant,
)

HEADERS = {"X-API-Key": "test-token"}
DOMAIN = "retailpilot.myshopify.com"
NOW = datetime.now(timezone.utc)


def seed(make_session):
    with make_session() as session:
        shop = Shop(domain=DOMAIN, name="RetailPilot")
        session.add(shop)
        session.flush()

        own = Competitor(name="RetailPilot (own store)", base_url=f"https://{DOMAIN}", shop_id=shop.id)
        rival = Competitor(name="rival.example", base_url="https://rival.example", shop_id=shop.id)
        session.add_all([own, rival])
        session.flush()

        own_product = Product(competitor=own, shopify_product_id=1, handle="board", title="Board")
        rival_product = Product(competitor=rival, shopify_product_id=2, handle="rival-board", title="Rival Board")
        session.add_all([own_product, rival_product])
        session.flush()

        own_variant = Variant(product=own_product, shopify_variant_id=10, title="9", units_sold_30d=30)
        rival_variant = Variant(product=rival_product, shopify_variant_id=20, title="M")
        session.add_all([own_variant, rival_variant])
        session.flush()

        session.add(PriceSnapshot(variant=own_variant, price=Decimal("100.00"), available=True,
                                  quantity=3, captured_at=NOW - timedelta(days=1)))
        session.add(PriceSnapshot(variant=rival_variant, price=Decimal("50.00"), available=True,
                                  quantity=None, captured_at=NOW - timedelta(days=2)))
        session.add(PriceSnapshot(variant=rival_variant, price=Decimal("45.00"), available=True,
                                  quantity=None, captured_at=NOW - timedelta(days=1)))

        session.add(ReturnSuggestion(shopify_return_id=501, return_name="#1003-R9", order_name="#1003",
                                     recommendation="approve", reason="test"))
        session.add(AbandonedCheckout(shopify_checkout_id=601, name="DEMO", created_at=NOW - timedelta(days=1),
                                      total=Decimal("750.00"), currency="PKR", items_summary="1 x Board",
                                      status="open", last_seen_at=NOW))
        session.add(ListingSuggestion(shopify_product_id=1, handle="board", current_title="Board",
                                      suggested_title="Board", suggested_description="A board.",
                                      notes="test", source_hash="x" * 64))
        session.commit()


@pytest.fixture
def client():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    make_session = sessionmaker(bind=engine, expire_on_commit=False)
    seed(make_session)

    def override():
        with make_session() as session:
            yield session

    app.dependency_overrides[get_session] = override
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health_is_public(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_missing_key_is_rejected(client):
    assert client.get(f"/api/stores/{DOMAIN}/overview").status_code == 401


def test_wrong_key_is_rejected(client):
    r = client.get(f"/api/stores/{DOMAIN}/overview", headers={"X-API-Key": "wrong"})
    assert r.status_code == 401


def test_unknown_store_is_404(client):
    r = client.get("/api/stores/nope.myshopify.com/overview", headers=HEADERS)
    assert r.status_code == 404


def test_overview_counts_only_own_store(client):
    data = client.get(f"/api/stores/{DOMAIN}/overview", headers=HEADERS).json()
    assert data["variants_tracked"] == 1
    assert data["reorder_warnings"] == 1
    assert data["changes_last_7_days"] == 0
    assert data["last_check"] is not None


def test_reorder_matches_the_formula(client):
    data = client.get(f"/api/stores/{DOMAIN}/reorder", headers=HEADERS).json()
    item = data["items"][0]
    assert item["quantity_left"] == 3
    assert item["days_left"] == 3.0
    assert item["suggested_order"] == 18


def test_competitors_exclude_own_store_and_report_changes(client):
    data = client.get(f"/api/stores/{DOMAIN}/competitors", headers=HEADERS).json()
    assert [c["name"] for c in data["competitors"]] == ["rival.example"]
    assert len(data["recent_changes"]) == 1
    change = data["recent_changes"][0]
    assert change["old_price"] == 50.0
    assert change["new_price"] == 45.0


def test_checkouts_summary(client):
    data = client.get(f"/api/stores/{DOMAIN}/checkouts", headers=HEADERS).json()
    assert data["open_count"] == 1
    assert data["open_value"] == 750.0


def test_returns_and_listings_are_served(client):
    returns = client.get(f"/api/stores/{DOMAIN}/returns", headers=HEADERS).json()
    listings = client.get(f"/api/stores/{DOMAIN}/listings", headers=HEADERS).json()
    assert len(returns["items"]) == 1
    assert len(listings["items"]) == 1

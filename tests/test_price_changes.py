from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from collector.sync import find_low_stock, sync_competitor
from db.models import Base, Competitor


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def _products(price="10.00", available=True, quantity=5):
    return [{
        "id": 1001,
        "title": "Test Board",
        "handle": "test-board",
        "variants": [{
            "id": 5001,
            "title": "Default Title",
            "price": price,
            "compare_at_price": None,
            "available": available,
            "quantity": quantity,
        }],
    }]


def _competitor(session):
    competitor = Competitor(name="Store A", base_url="https://store-a.example")
    session.add(competitor)
    session.flush()
    return competitor


def test_first_run_saves_baseline_with_no_changes():
    with Session(_db()) as session:
        competitor = _competitor(session)
        changes = sync_competitor(session, competitor, _products())
        session.commit()
        assert changes == []


def test_identical_run_reports_no_changes():
    with Session(_db()) as session:
        competitor = _competitor(session)
        sync_competitor(session, competitor, _products("10.00"))
        session.commit()
        changes = sync_competitor(session, competitor, _products("10.00"))
        session.commit()
        assert changes == []


def test_price_change_is_detected():
    with Session(_db()) as session:
        competitor = _competitor(session)
        sync_competitor(session, competitor, _products("10.00"))
        session.commit()
        changes = sync_competitor(session, competitor, _products("8.50"))
        session.commit()
        assert len(changes) == 1
        assert "10" in changes[0]["old"]
        assert "8.5" in changes[0]["new"]


def test_stock_change_is_detected():
    with Session(_db()) as session:
        competitor = _competitor(session)
        sync_competitor(session, competitor, _products(available=True))
        session.commit()
        changes = sync_competitor(session, competitor, _products(available=False))
        session.commit()
        assert len(changes) == 1
        assert "out of stock" in changes[0]["new"]


def test_low_stock_alert_fires_once_when_crossing_threshold():
    with Session(_db()) as session:
        competitor = _competitor(session)
        sync_competitor(session, competitor, _products(quantity=10))
        session.commit()
        low = find_low_stock(session, competitor, _products(quantity=3), threshold=5)
        assert len(low) == 1
        assert low[0]["quantity"] == 3
        sync_competitor(session, competitor, _products(quantity=3))
        session.commit()
        low_again = find_low_stock(session, competitor, _products(quantity=2), threshold=5)
        assert low_again == []

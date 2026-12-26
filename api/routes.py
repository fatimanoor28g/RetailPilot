import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.deps import get_session
from collector.stock_sales import reorder_suggestion
from db.models import (
    AbandonedCheckout,
    Competitor,
    ListingSuggestion,
    PriceSnapshot,
    Product,
    ReturnSuggestion,
    Shop,
    Variant,
)

router = APIRouter(prefix="/api/stores/{domain}", tags=["stores"])

REORDER_THRESHOLD = int(os.environ.get("REORDER_THRESHOLD", "5"))
CHANGE_WINDOW_DAYS = 7
CHECKOUT_WINDOW_DAYS = 7
MAX_ITEMS = 100


def _iso(value):
    return value.isoformat() if value is not None else None


def _money(value):
    return float(value) if value is not None else None


def _shop(session: Session, domain: str) -> Shop:
    shop = session.scalar(select(Shop).where(Shop.domain == domain))
    if shop is None:
        raise HTTPException(status_code=404, detail="Store not found")
    return shop


def _own_competitor(session: Session, shop: Shop):
    return session.scalar(select(Competitor).where(Competitor.base_url == f"https://{shop.domain}"))


def _competitor_list(session: Session, shop: Shop, own_id):
    query = select(Competitor).where(Competitor.shop_id == shop.id).order_by(Competitor.name)
    return [c for c in session.scalars(query).all() if c.id != own_id]


def _is_collected_store(shop: Shop) -> bool:
    """Returns, checkouts and listings have no shop_id yet, so they belong to the own store only."""
    own = os.environ.get("SHOPIFY_SHOP", "retailpilot")
    return shop.domain == f"{own}.myshopify.com"


def _latest_rows(session: Session, competitor_ids: list[int]):
    """Newest snapshot per variant, for the given competitors."""
    if not competitor_ids:
        return []
    newest = (
        select(func.max(PriceSnapshot.id).label("id"))
        .group_by(PriceSnapshot.variant_id)
        .subquery()
    )
    return session.execute(
        select(PriceSnapshot, Variant, Product, Competitor)
        .join(newest, newest.c.id == PriceSnapshot.id)
        .join(Variant, Variant.id == PriceSnapshot.variant_id)
        .join(Product, Product.id == Variant.product_id)
        .join(Competitor, Competitor.id == Product.competitor_id)
        .where(Competitor.id.in_(competitor_ids))
    ).all()


def _changes(session: Session, competitor_ids: list[int]):
    """Price or stock changes between consecutive snapshots inside the window."""
    if not competitor_ids:
        return []
    since = datetime.now(timezone.utc) - timedelta(days=CHANGE_WINDOW_DAYS)
    rows = session.execute(
        select(PriceSnapshot, Variant, Product, Competitor)
        .join(Variant, Variant.id == PriceSnapshot.variant_id)
        .join(Product, Product.id == Variant.product_id)
        .join(Competitor, Competitor.id == Product.competitor_id)
        .where(Competitor.id.in_(competitor_ids), PriceSnapshot.captured_at >= since)
        .order_by(Variant.id, PriceSnapshot.captured_at, PriceSnapshot.id)
    ).all()

    changes = []
    previous = {}
    for snap, variant, product, competitor in rows:
        last = previous.get(variant.id)
        if last is not None and (last.price != snap.price or last.available != snap.available):
            changes.append({
                "time": _iso(snap.captured_at),
                "competitor": competitor.name,
                "product": product.title,
                "variant": variant.title,
                "old_price": _money(last.price),
                "new_price": _money(snap.price),
                "old_available": last.available,
                "new_available": snap.available,
            })
        previous[variant.id] = snap
    changes.sort(key=lambda c: c["time"], reverse=True)
    return changes[:MAX_ITEMS]


def _reorder_items(rows):
    items = []
    for snap, variant, product, _competitor in rows:
        if snap.quantity is None or snap.quantity > REORDER_THRESHOLD:
            continue
        days_left, suggested = reorder_suggestion(snap.quantity, variant.units_sold_30d)
        items.append({
            "product": product.title,
            "variant": variant.title,
            "quantity_left": snap.quantity,
            "units_sold_30d": variant.units_sold_30d,
            "days_left": days_left,
            "suggested_order": suggested,
            "last_checked": _iso(snap.captured_at),
        })
    items.sort(key=lambda i: i["quantity_left"])
    return items


@router.get("/overview")
def overview(domain: str, session: Session = Depends(get_session)):
    shop = _shop(session, domain)
    own = _own_competitor(session, shop)
    own_ids = [own.id] if own else []
    rows = _latest_rows(session, own_ids)
    last_check = max((r[0].captured_at for r in rows), default=None)
    return {
        "store": shop.domain,
        "variants_tracked": len(rows),
        "last_check": _iso(last_check),
        "reorder_warnings": len(_reorder_items(rows)),
        "changes_last_7_days": len(_changes(session, own_ids)),
    }


@router.get("/reorder")
def reorder(domain: str, session: Session = Depends(get_session)):
    shop = _shop(session, domain)
    own = _own_competitor(session, shop)
    rows = _latest_rows(session, [own.id] if own else [])
    return {"store": shop.domain, "threshold": REORDER_THRESHOLD, "items": _reorder_items(rows)}


@router.get("/competitors")
def competitors(domain: str, session: Session = Depends(get_session)):
    shop = _shop(session, domain)
    own = _own_competitor(session, shop)
    rivals = _competitor_list(session, shop, own.id if own else None)
    ids = [c.id for c in rivals]
    rows = _latest_rows(session, ids)
    summary = []
    for c in rivals:
        mine = [r for r in rows if r[3].id == c.id]
        summary.append({
            "name": c.name,
            "base_url": c.base_url,
            "variants_tracked": len(mine),
            "last_check": _iso(max((r[0].captured_at for r in mine), default=None)),
        })
    return {"store": shop.domain, "competitors": summary, "recent_changes": _changes(session, ids)}


@router.get("/returns")
def returns(domain: str, session: Session = Depends(get_session)):
    shop = _shop(session, domain)
    if not _is_collected_store(shop):
        return {"store": shop.domain, "items": [], "note": "No return data for this store yet."}
    rows = session.scalars(
        select(ReturnSuggestion).order_by(ReturnSuggestion.created_at.desc()).limit(MAX_ITEMS)
    ).all()
    return {
        "store": shop.domain,
        "items": [
            {
                "return": r.return_name,
                "order": r.order_name,
                "recommendation": r.recommendation,
                "reason": r.reason,
                "recorded_at": _iso(r.created_at),
            }
            for r in rows
        ],
    }


@router.get("/checkouts")
def checkouts(domain: str, session: Session = Depends(get_session)):
    shop = _shop(session, domain)
    if not _is_collected_store(shop):
        return {"store": shop.domain, "open_count": 0, "open_value": 0.0, "items": [],
                "note": "No checkout data for this store yet."}
    since = datetime.now(timezone.utc) - timedelta(days=CHECKOUT_WINDOW_DAYS)
    rows = session.scalars(
        select(AbandonedCheckout)
        .where(AbandonedCheckout.created_at >= since)
        .order_by(AbandonedCheckout.created_at.desc())
        .limit(MAX_ITEMS)
    ).all()
    open_rows = [r for r in rows if r.status == "open"]
    return {
        "store": shop.domain,
        "open_count": len(open_rows),
        "open_value": round(sum(float(r.total) for r in open_rows), 2),
        "items": [
            {
                "checkout": r.name,
                "total": _money(r.total),
                "currency": r.currency,
                "items": r.items_summary,
                "status": r.status,
                "created_at": _iso(r.created_at),
            }
            for r in rows
        ],
    }


@router.get("/listings")
def listings(domain: str, session: Session = Depends(get_session)):
    shop = _shop(session, domain)
    if not _is_collected_store(shop):
        return {"store": shop.domain, "items": [], "note": "No listing data for this store yet."}
    rows = session.scalars(
        select(ListingSuggestion).order_by(ListingSuggestion.created_at.desc()).limit(MAX_ITEMS)
    ).all()
    return {
        "store": shop.domain,
        "items": [
            {
                "current_title": r.current_title,
                "suggested_title": r.suggested_title,
                "suggested_description": r.suggested_description,
                "why": r.notes,
                "created_at": _iso(r.created_at),
            }
            for r in rows
        ],
    }

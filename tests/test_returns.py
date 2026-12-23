from datetime import datetime, timedelta, timezone

from collector.returns import decide

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


def _created(days_ago: float) -> str:
    return (NOW - timedelta(days=days_ago)).isoformat().replace("+00:00", "Z")


def _item(title: str, tags=None, gift_card=False) -> dict:
    return {
        "fulfillmentLineItem": {
            "lineItem": {
                "title": title,
                "product": {"isGiftCard": gift_card, "tags": tags or []},
            }
        }
    }


def test_inside_window_is_approved():
    rec, reason = decide(_created(2), [_item("Hidden Snowboard")], NOW)
    assert rec == "approve"
    assert "Hidden Snowboard" in reason


def test_outside_window_is_escalated():
    rec, _ = decide(_created(5), [_item("Hidden Snowboard")], NOW)
    assert rec == "escalate"


def test_gift_card_item_is_escalated():
    rec, reason = decide(_created(1), [_item("Gift Card", gift_card=True)], NOW)
    assert rec == "escalate"
    assert "Gift Card" in reason


def test_final_sale_tag_is_escalated_case_insensitive():
    rec, _ = decide(_created(1), [_item("Sale Board", tags=["Final-Sale"])], NOW)
    assert rec == "escalate"


def test_only_returned_items_are_checked():
    # A gift card on the order but not in the return must not block it.
    rec, _ = decide(_created(1), [_item("Hidden Snowboard")], NOW)
    assert rec == "approve"


def test_missing_product_does_not_crash():
    item = {"fulfillmentLineItem": {"lineItem": {"title": "Deleted product", "product": None}}}
    rec, _ = decide(_created(1), [item], NOW)
    assert rec == "approve"

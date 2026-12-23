import math

from collector.stock_sales import LEAD_TIME_DAYS, SAFETY_DAYS, SALES_WINDOW_DAYS, reorder_suggestion


def test_no_sales_means_no_suggestion():
    assert reorder_suggestion(quantity=5, units_sold=0) == (None, None)
    assert reorder_suggestion(quantity=5, units_sold=None) == (None, None)


def test_missing_quantity_means_no_suggestion():
    assert reorder_suggestion(quantity=None, units_sold=30) == (None, None)


def test_days_left_and_suggested_order():
    # 30 units over a 30-day window means 1 unit per day.
    days_left, suggested = reorder_suggestion(quantity=3, units_sold=SALES_WINDOW_DAYS)
    assert days_left == 3.0
    target = 1.0 * (LEAD_TIME_DAYS + SAFETY_DAYS)
    assert suggested == math.ceil(target - 3)


def test_zero_or_negative_stock_has_zero_days_left():
    days_left, suggested = reorder_suggestion(quantity=0, units_sold=SALES_WINDOW_DAYS)
    assert days_left == 0.0
    assert suggested == math.ceil(1.0 * (LEAD_TIME_DAYS + SAFETY_DAYS))
    days_left, _ = reorder_suggestion(quantity=-1, units_sold=SALES_WINDOW_DAYS)
    assert days_left == 0.0


def test_enough_stock_suggests_zero():
    _, suggested = reorder_suggestion(quantity=500, units_sold=SALES_WINDOW_DAYS)
    assert suggested == 0

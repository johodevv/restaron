"""Snapshot the restaurant tariff at order creation; subsequent edits reuse it."""
from app.core.money import money, money_sum, percent


def delivery_fee_values(mode, value):
    return (value if mode == 'percent' else 0, money(value) if mode == 'fixed' else 0)


def initial_fees(order_type, settings):
    if order_type == "takeaway":
        return 0.0, 0.0
    if order_type == "delivery":
        mode = getattr(settings, "delivery_fee_mode", "none")
        value = getattr(settings, "delivery_fee_value", 0) or 0
        return delivery_fee_values(mode, value)
    rate = getattr(settings, "service_fee_percent", None)
    return (12.0 if rate is None else rate), 0.0


def takeaway_items_amount(order, items) -> float:
    """«С собой» lines left out of the service-fee percent (restaurant setting, saved on the order)."""
    if getattr(order, "service_fee_takeaway_items", False) or order.order_type == "delivery":
        return 0.0
    return money_sum((item.total_price or 0) for item in items or () if getattr(item, "is_takeaway", False))


def order_fee_amount(order, subtotal, rate, items=None):
    """`items`: the order's lines; when omitted they must already be loaded on `order`."""
    if subtotal <= 0 or (order.order_type == "takeaway" and not order.is_paid):
        return 0.0
    fixed = getattr(order, "service_fee_fixed", 0) or 0
    if fixed:
        return money(fixed)  # admin typed the amount — it stays as typed
    if items is None:
        items = order.__dict__.get("items")  # never lazy-load inside async code
        if items is None:
            raise RuntimeError("order_fee_amount: buyurtma qatorlari yuklanmagan")
    return percent(max(0.0, subtotal - takeaway_items_amount(order, items)), rate)


def combined_fees(orders, fallback):
    """Group across rates only after rounding each order at its saved tariff."""
    rates = set()
    fees = []
    for order in orders:
        rate = fallback if order.service_fee_percent is None else order.service_fee_percent
        rates.add(rate)
        subtotal = money_sum(item.total_price for item in order.items)
        fee = order.service_fee_amount if order.is_paid else order_fee_amount(order, subtotal, rate)
        fees.append(fee)
    rate = next(iter(rates)) if len(rates) == 1 else (0 if rates else fallback)
    return rate, money_sum(fees), len(rates) > 1

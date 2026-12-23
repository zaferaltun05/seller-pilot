"""Invented data for a first look. It is only written into an empty ledger and marked as an example."""
from __future__ import annotations

from datetime import date, timedelta
from random import Random

from .store import Store


def fill(store: Store) -> None:
    today = date.today()
    start = today.replace(day=1)
    for _ in range(5):
        start = (start - timedelta(days=1)).replace(day=1)
    random = Random(7)
    store.save_shop({"name": "Etsy – Clay Corner", "currency": "USD"})
    store.save_shop({"name": "Pazar Tezgâhı", "currency": "TRY"})
    products = [("MUG-01", "Speckled mug", 28, "8.50", "4.80", 60), ("BOWL-02", "Breakfast bowl", 34, "10.20", "5.60", 45), ("VASE-03", "Bud vase", 42, "13.00", "6.40", 24), ("SPOON-04", "Spoon rest", 16, "5.10", "3.90", 70)]
    for sku, title, price, goods, shipping, stock in products:
        store.save_product({"sku": sku, "title": title, "currency": "USD", "price": price, "goods": goods, "shipping": shipping, "stock": stock, "stock_date": start.isoformat(), "low_stock": 12})
    raised = start + timedelta(days=75)
    store.save_product({"old": "VASE-03", "sku": "VASE-03", "title": "Bud vase", "currency": "USD", "price": 42, "low_stock": 12, "goods": "14.60", "shipping": "6.40", "valid_from": raised.isoformat()})
    example = "Invented example rate"
    store.save_rule({"shop": "Etsy – Clay Corner", "valid_from": start.isoformat(), "percent": "9.5", "fixed": "0.45", "tax_percent": "2", "note": example})
    store.save_rule({"shop": "Pazar Tezgâhı", "valid_from": start.isoformat(), "percent": "5", "minimum": "10", "tax_percent": "1", "note": example})
    month = start
    while month <= today:
        after = (month + timedelta(days=32)).replace(day=1)
        store.save_rate({"date": month.isoformat(), "source": "USD", "target": "TRY", "rate": 40 + random.randint(0, 40) / 10, "note": example})
        store.save_ad({"shop": "Etsy – Clay Corner", "first": month.isoformat(), "last": (after - timedelta(days=1)).isoformat(), "amount": 18 + random.randint(0, 9), "note": "Listing ads"})
        month = after
    for i in range(64):
        day = start + timedelta(days=int((today - start).days * i / 63))
        bazaar = i % 5 == 4
        chosen = random.sample(products, 2 if i % 4 == 0 else 1)
        lines = [{"sku": p[0], "quantity": (n := random.choice((1, 1, 1, 2))), "amount": p[2] * n * (38 if bazaar else 1)} for p in chosen]
        order = {"shop": "Pazar Tezgâhı" if bazaar else "Etsy – Clay Corner", "number": f"{'P' if bazaar else 'E'}-{1001 + i}", "date": day.isoformat(), "lines": lines, "shipping_charged": 0 if bazaar else 4.5, "discount": 6 if i % 9 == 3 else 0}
        if i == 27:
            order |= {"refund": 20, "fee_returned": 2, "note": "Arrived chipped, part of the price returned"}
        if i == 41:
            order |= {"cancelled": True}
        if i == 50:
            order |= {"discount": 14, "shipping_cost": 17.5, "note": "Express parcel at our cost"}
        store.save_order(order)
    store.mark_sample()

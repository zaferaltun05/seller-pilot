import pytest

from sellerpilot.store import Store


@pytest.fixture
def store(tmp_path):
    result = Store(tmp_path / "ledger.db")
    yield result
    result.close()


@pytest.fixture
def shop(store):
    """A shop in USD with two products: A costs 5 + 3 shipping, B costs 7 + 4 shipping."""
    store.save_shop({"name": "Etsy", "currency": "USD"})
    store.save_product({"sku": "A", "title": "Mug", "currency": "USD", "price": "20", "goods": "5", "shipping": "3", "stock": 10, "stock_date": "2026-01-01"})
    store.save_product({"sku": "B", "title": "Bowl", "currency": "USD", "price": "30", "goods": "7", "shipping": "4", "stock": 10, "stock_date": "2026-01-01"})
    return store


@pytest.fixture
def order(shop):
    def add(number="1", date="2026-01-10", lines=(("A", 1, "20"),), **rest):
        return shop.save_order({"shop": "Etsy", "number": number, "date": date, "lines": [{"sku": s, "quantity": q, "amount": a} for s, q, a in lines], **rest})

    return add

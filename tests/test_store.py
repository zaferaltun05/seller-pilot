from decimal import Decimal as D
import sqlite3

import pytest

from sellerpilot import reports, sample
from sellerpilot.finance import PARTS, InputError
from sellerpilot.store import KEEP_BACKUPS, Store


def only(store):
    [o] = store.orders()
    return o


def stock(store, sku):
    return next(p["stock"] for p in store.products() if p["sku"] == sku)


def refused(key, action, *args):
    with pytest.raises(InputError) as e:
        action(*args)
    assert e.value.key == key


def test_order_with_three_lines_is_added_edited_and_cancelled(shop, order):
    identity = order(lines=[("A", 1, "20"), ("B", 1, "30"), ("a", 2, "40")])
    o = only(shop)
    assert len(o["lines"]) == 3
    assert o["figures"].profit == 90 - (15 + 7) - 4  # one parcel: the highest shipping cost
    assert (stock(shop, "A"), stock(shop, "B")) == (7, 9)
    shop.save_order({"id": identity, "shop": "Etsy", "number": "1", "date": "2026-01-10", "lines": [{"sku": "A", "quantity": 1, "amount": "20"}]})
    assert only(shop)["figures"].profit == 12
    assert (stock(shop, "A"), stock(shop, "B")) == (9, 10)
    shop.save_order({"id": identity, "shop": "Etsy", "number": "1", "date": "2026-01-10", "cancelled": True, "lines": [{"sku": "A", "quantity": 1, "amount": "20"}]})
    assert only(shop)["figures"].profit == 0
    assert stock(shop, "A") == 10


def test_old_orders_keep_the_cost_and_the_fee_of_their_day(shop, order):
    shop.save_rule({"shop": "etsy", "percent": "10"})
    order("1", "2026-01-10")
    order("2", "2026-02-10")
    before = [o["figures"].profit for o in shop.orders()]
    assert before == [10, 10]
    shop.save_product({"old": "A", "sku": "A", "currency": "USD", "goods": "9", "shipping": "3", "valid_from": "2026-02-01"})
    shop.save_rule({"shop": "Etsy", "percent": "20", "valid_from": "2026-02-01"})
    assert [o["figures"].profit for o in shop.orders()] == [4, 10]
    refused("exists", shop.save_rule, {"shop": "Etsy", "percent": "30", "valid_from": "2026-02-01"})


def test_a_partial_refund_returns_only_the_chosen_fee(shop, order):
    shop.save_rule({"shop": "Etsy", "percent": "10"})
    order(refund="10", fee_returned="0.50")
    f = only(shop)["figures"]
    assert (f.fee, f.goods, f.profit) == (D("1.50"), 5, D("0.50"))


def test_returned_pieces_go_back_to_stock_and_cost_nothing(shop):
    line = {"sku": "A", "quantity": 3, "amount": "60", "returned": 1}
    shop.save_order({"shop": "Etsy", "number": "1", "date": "2026-01-10", "refund": "20", "lines": [line]})
    assert only(shop)["figures"].goods == 10
    assert stock(shop, "A") == 8
    refused("returnedTooMany", shop.save_order, {"shop": "Etsy", "number": "2", "date": "2026-01-10", "lines": [line | {"returned": 4}]})


def test_period_ads_are_shared_without_a_rest(shop, order):
    for i in range(3):
        order(str(i))
    order("late", "2026-03-01")
    order("cancelled", cancelled=True)
    shop.save_ad({"shop": "Etsy", "first": "2026-01-01", "last": "2026-01-31", "amount": "10"})
    ads = {o["number"]: o["figures"].ads for o in shop.orders()}
    assert sum(ads.values()) == 10 and ads["late"] == ads["cancelled"] == 0
    refused("badPeriod", shop.save_ad, {"shop": "Etsy", "first": "2026-01-02", "last": "2026-01-01", "amount": "1"})


def test_currencies_are_never_added_without_a_rate(shop, order):
    order()
    shop.save_shop({"name": "Pazar", "currency": "TRY"})
    shop.save_order({"shop": "Pazar", "number": "1", "date": "2026-01-10", "lines": [{"sku": "A", "quantity": 1, "amount": "800"}]})
    data = reports.overview(shop, shop.orders())
    assert (data["total"]["profit"], data["excluded"], data["problems"]["missingRate"]) == ("12.00", 1, 1)
    shop.save_rate({"date": "2026-01-11", "source": "USD", "target": "TRY", "rate": "40"})
    assert reports.overview(shop, shop.orders())["excluded"] == 1  # the rate is younger than the order
    shop.save_rate({"date": "2026-01-01", "source": "USD", "target": "TRY", "rate": "40"})
    shop.save_rate({"date": "2026-01-05", "source": "USD", "target": "TRY", "rate": "50"})
    data = reports.overview(shop, shop.orders())
    assert data["total"]["profit"] == "20.00"  # 12 + 800 / 50 − 8
    assert data["rates"] == [{"pair": "USD/TRY", "date": "2026-01-05", "rate": "50", "orders": 1}]


def test_missing_costs_and_fees_are_named(shop):
    shop.save_product({"sku": "C", "currency": "USD"})
    shop.save_order({"shop": "Etsy", "number": "1", "date": "2026-01-10", "lines": [{"sku": "C", "quantity": 1, "amount": "5"}]})
    assert only(shop)["problems"] == ["missingCost", "missingRule"]


def test_orders_that_make_no_sense_are_refused(shop, order):
    order()
    refused("duplicateOrder", order)
    refused("discountTooLarge", lambda: order("2", discount="21"))
    refused("refundTooLarge", lambda: order("2", refund="21"))
    refused("feeTooLarge", lambda: order("2", fee_returned="21"))
    refused("badDate", lambda: order("2", "2026-02-30"))
    refused("notFound", lambda: order("2", lines=[("none", 1, "1")]))
    refused("missingField", lambda: order("2", lines=[]))
    refused("badCurrency", lambda: order("2", currency="dollar"))
    assert len(shop.orders()) == 1


def test_stock_is_the_sum_of_its_history(shop, order):
    order(lines=[("A", 4, "80")])
    shop.change_stock("a", "5", "delivery")
    shop.change_stock("A", "-2", "broken")
    assert stock(shop, "A") == 9 == sum(m["change"] for m in shop.stock_history("A"))
    refused("negativeStock", shop.change_stock, "A", "-10", "")
    refused("notWhole", shop.change_stock, "A", "0", "")
    refused("productInUse", shop.delete_product, "A")
    refused("shopInUse", shop.delete_shop, "Etsy")


def test_sales_before_the_first_stock_entry_do_not_count(shop, order):
    order("old", "2025-12-31", lines=[("A", 5, "100")])
    assert stock(shop, "A") == 10
    order("new", "2026-01-01", lines=[("A", 5, "100")])
    assert stock(shop, "A") == 5
    shop.save_product({"sku": "C", "currency": "USD"})
    order("c", lines=[("C", 5, "100")])
    assert stock(shop, "C") == 0
    shop.change_stock("C", "8", "counted", "2026-02-01")
    assert stock(shop, "C") == 8


def test_fixed_fees_are_converted_for_orders_in_another_currency(shop, order):
    shop.save_rule({"shop": "Etsy", "percent": "0", "fixed": "0.50", "minimum": "1"})
    order(currency="TRY", lines=[("A", 1, "800")])
    assert only(shop)["problems"] == ["missingRate"]
    shop.save_rate({"date": "2026-01-01", "source": "USD", "target": "TRY", "rate": "40"})
    assert (only(shop)["figures"].fee, only(shop)["base"].fee) == (40, 1)


def test_every_table_adds_up_to_the_total(store):
    sample.fill(store)
    data = reports.overview(store, store.orders())
    for table in ("periods", "shops", "products"):
        for part in (*PARTS, "profit"):
            assert sum(D(r[part]) for r in data[table]) == D(data["total"][part]), (table, part)
    by_shop = [reports.overview(store, reports.select(store, shop=s["name"]))["total"]["profit"] for s in data["shops"]]
    assert sum(map(D, by_shop)) == D(data["total"]["profit"])
    some = reports.select(store, first=data["periods"][1]["name"] + "-01", last=data["periods"][1]["name"] + "-31")
    assert reports.overview(store, some)["total"]["profit"] == data["periods"][1]["profit"]
    assert len(reports.select(store, problem="loss")) and len(reports.select(store, problem="cancelled")) == 1
    assert len(reports.select(store, search="chipped")) == 1


def test_a_backup_brings_the_same_totals_back(shop, order, tmp_path):
    shop.save_rule({"shop": "Etsy", "percent": "7.5", "fixed": "0.33"})
    order(lines=[("A", 2, "39.99"), ("B", 1, "29.95")])
    before = shop.orders()
    copy = shop.backup()
    shop.clear()
    assert shop.is_empty() and shop.orders() == []
    shop.restore(copy)
    assert shop.orders() == before
    shop.close()
    again = Store(shop.path)
    assert again.orders() == before
    again.close()


def test_only_whole_ledgers_are_restored(shop, order, tmp_path):
    order()
    text = tmp_path / "text.db"
    text.write_bytes(b"no database")
    other = tmp_path / "other.db"
    with sqlite3.connect(other) as db:
        db.execute("CREATE TABLE orders (id)")
    db.close()
    damaged = tmp_path / "damaged.db"
    damaged.write_bytes(shop.backup().read_bytes()[:9000])
    for bad in (text, other, damaged):
        refused("badBackup", shop.restore, bad)
    newer = shop.backup()
    with sqlite3.connect(newer) as db:
        db.execute("PRAGMA user_version = 99")
    db.close()
    refused("newerFormat", shop.restore, newer)
    assert len(shop.orders()) == 1


def test_old_backups_are_removed(shop):
    for _ in range(KEEP_BACKUPS + 3):
        newest = shop.backup()
    assert len(shop.backups()) == KEEP_BACKUPS and shop.backups()[0] == newest


def test_two_windows_see_the_same_ledger(shop, order):
    other = Store(shop.path)
    assert other.orders() == []
    order()
    assert len(other.orders()) == 1
    other.close()


def test_a_failed_write_changes_nothing(shop, order):
    with pytest.raises(RuntimeError):
        with shop.write() as db:
            db.execute("DELETE FROM products")
            raise RuntimeError
    assert len(shop.products()) == 2

from decimal import Decimal as D
import random

import pytest

from sellerpilot.finance import InputError, Rule, cents, desi, money, number, order_figures, price_for, share, simulate, split, whole


@pytest.mark.parametrize("text, expected", [
    ("1.234,56", "1234.56"), ("1,234.56", "1234.56"), ("$12.5", "12.50"), ("12,5 TL", "12.50"), ("1 234,50 €", "1234.50"), ("TRY 5", "5.00"),
    ("1.234.567", "1234567.00"), ("1 234 567", "1234567.00"), ("5 USD 5", None), ("1 2", None), ("5abc", None), ("0.005", None), ("1,234", None), ("NaN", None), ("inf", None), ("1e5", None), ("", None), ("12,34,5", None), ("1.23,456.7", None), ("-5", None), ("9" * 13, None),
])
def test_money_reads_what_is_clear_and_refuses_the_rest(text, expected):
    if expected:
        assert money(text) == D(expected)
    else:
        with pytest.raises(InputError):
            money(text)


def test_money_with_a_known_decimal_sign():
    assert money("1,234", ".") == 1234
    assert money("1.234", ",") == 1234
    assert money("(5.00)", ".", negative=True) == -5
    with pytest.raises(InputError):
        money("1,23", ".")


def test_rates_and_whole_numbers():
    assert number("6,5") == number("6.5") == D("6.5")
    assert whole("3.0") == 3
    for bad in ("1.5", "x", "-1"):
        with pytest.raises(InputError):
            whole(bad)


def figures(rule, **given):
    values = dict.fromkeys(("items", "discount", "shipping_charged", "goods", "shipping", "ads", "refund", "fee_returned"), D(0))
    return order_figures(**values | {k: D(v) for k, v in given.items()}, rule=rule)


def test_profit_of_an_order():
    rule = Rule(percent=D("6.5"), fixed=D("0.25"), tax_percent=D(2), customs_percent=D(10))
    f = figures(rule, items="40", discount="4", shipping_charged="5", goods="12", shipping="6", ads="1.50", refund="10", fee_returned="0.50")
    assert (f.revenue, f.fee, f.tax, f.customs) == (D(41), D("2.42"), D("0.62"), D("1.20"))  # fee 2.915 → 2.92 − 0.50
    assert f.profit == D(41) - 10 - 12 - 6 - D("2.42") - D("0.62") - D("1.20") - D("1.50")


def test_free_orders_have_no_fee():
    assert Rule(fixed=D("0.25"), minimum=D(3)).fee(D(0)) == 0


def test_break_even_gives_zero_within_one_cent():
    random.seed(1)
    for _ in range(2000):
        rule = Rule(D(random.randint(0, 300)) / 10, D(random.randint(0, 100)) / 100, D(random.randint(0, 500)) / 100, D(random.randint(0, 200)) / 10, D(random.randint(0, 200)) / 10)
        known = {"goods": D(random.randint(0, 9000)) / 100, "shipping": D(random.randint(0, 2000)) / 100, "ads": D(random.randint(0, 500)) / 100}
        price = price_for(rule, **known)
        f = order_figures(items=price, discount=D(0), shipping_charged=D(0), refund=D(0), fee_returned=D(0), rule=rule, **known)
        assert abs(f.profit) <= D("0.02"), (rule, known, price, f)


def test_the_minimum_fee_counts_for_the_break_even_price():
    assert price_for(Rule(percent=D(5), minimum=D(3)), goods=D(5), shipping=D(0), ads=D(0)) == 8


def test_target_price_and_impossible_target():
    rule = Rule(percent=D(10), tax_percent=D(20))
    price = price_for(rule, goods=D(10), shipping=D(0), ads=D(0), target=D(20))
    assert price == 20
    with pytest.raises(InputError, match="impossibleTarget"):
        price_for(rule, goods=D(10), shipping=D(0), ads=D(0), target=D(70))


def test_simulation_with_discount_and_free_shipping():
    r = simulate(Rule(percent=D(10)), price=D(50), discount=D(20), shipping_charged=D(5), free_shipping=True, goods=D(10), shipping=D(6), ads=D(0), target=D(95))
    assert (r["before"]["profit"], r["after"]["price"], r["after"]["profit"]) == ("33.50", "40.00", "20.00")
    assert r["break_even"] == "17.78"
    assert r["target_price"] is None


def test_parts_give_the_total_again():
    assert share(D("10.00"), 3) == [D("3.34"), D("3.33"), D("3.33")]
    random.seed(2)
    for _ in range(500):
        total = D(random.randint(-10000, 100000)) / 100
        weights = [D(random.randint(0, 5000)) / 100 for _ in range(random.randint(1, 7))]
        parts = split(total, weights)
        assert sum(parts) == total and all(p == cents(p) for p in parts)
    assert split(D(5), [D(0), D(0)]) == [D("2.50"), D("2.50")]


def test_desi():
    assert desi(D(40), D(30), D(20), D(3000)) == {"desi": "8.00", "charged": "8.00"}
    assert desi(D(40), D(30), D(20), D(5000), D(6)) == {"desi": "4.80", "charged": "6.00"}
    with pytest.raises(InputError):
        desi(D(40), D(30), D(20), D(0))

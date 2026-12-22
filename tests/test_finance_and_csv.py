from decimal import Decimal
import pytest

from sellerpilot.csv_io import (
    ETSY_TEMPLATE_CSV,
    SHOPIFY_TEMPLATE_CSV,
    decode_csv_bytes,
    export_orders_csv,
    import_orders_csv,
)
from sellerpilot.finance import (
    FeeRule,
    calculate_break_even_price,
    calculate_desi,
    compute_order_profit,
    simulate_discount,
    suggest_price_for_margin,
)
from sellerpilot.store import SellerStore


def test_exact_decimal_profit_and_loss_calculation():
    etsy = FeeRule("r1", "Etsy", "Etsy", Decimal("9.50"), Decimal("0.45"), Decimal("0.20"), Decimal("0.00"))
    # Profitable order: rev=62.00, cogs=19.00, ship=5.80, fee=62*0.095+0.45=6.34, ads=3.50 -> net=27.36
    bd = compute_order_profit("O1", 2, Decimal("56.00"), Decimal("6.00"), Decimal("9.50"), Decimal("5.80"), Decimal("3.50"), Decimal("0.00"), etsy)
    assert bd.revenue == Decimal("62.00")
    assert bd.commission_fee == Decimal("6.34")
    assert bd.net_profit == Decimal("27.36")
    assert bd.is_loss is False

    # Loss order under heavy discount + free shipping
    loss = compute_order_profit("O2", 1, Decimal("13.20"), Decimal("0.00"), Decimal("5.20"), Decimal("6.90"), Decimal("2.40"), Decimal("0.00"), etsy)
    assert loss.net_profit < Decimal("0.00")
    assert loss.is_loss is True


def test_break_even_margin_simulator_and_desi():
    etsy = FeeRule("r1", "Etsy", "Etsy", Decimal("9.50"), Decimal("0.45"), Decimal("0.00"), Decimal("0.00"))
    be = calculate_break_even_price(Decimal("9.50"), Decimal("4.80"), etsy.percent_rate, etsy.fixed_fee)
    # At break-even price, net profit must be within 1 cent of 0.00
    check = compute_order_profit("BE", 1, be, Decimal("0"), Decimal("9.50"), Decimal("4.80"), Decimal("0"), Decimal("0"), etsy)
    assert abs(check.net_profit) <= Decimal("0.01")

    p25 = suggest_price_for_margin(Decimal("9.50"), Decimal("4.80"), etsy.percent_rate, etsy.fixed_fee, Decimal("0"), Decimal("25"))
    assert p25 > be

    sim = simulate_discount(Decimal("28.00"), Decimal("20"), Decimal("4.50"), True, Decimal("9.50"), Decimal("4.80"), etsy)
    assert sim["discounted_price"] == "22.40"

    assert calculate_desi(Decimal("30"), Decimal("20"), Decimal("15"), Decimal("3000")) == Decimal("3.00")


def test_sqlite_store_stock_guard_and_csv_import_export(tmp_path):
    store = SellerStore(tmp_path / "sellerpilot.db")
    dash = store.get_dashboard()
    assert dash["kpis"]["order_count"] == 4
    assert dash["kpis"]["loss_orders"] >= 1
    assert dash["kpis"]["low_stock_count"] >= 1

    # Stock adjustment & negative-stock refusal
    updated = store.adjust_stock("TEE-BLK-L", -4, "shipment")
    assert updated["stock_qty"] == 20
    with pytest.raises(ValueError, match="negative stock"):
        store.adjust_stock("TEE-BLK-L", -999, "invalid")

    # Import Etsy template CSV + duplicate detection on second import
    res1 = import_orders_csv(store, ETSY_TEMPLATE_CSV)
    assert res1["detected_format"] == "etsy"
    assert res1["imported"] == 2
    assert res1["duplicates"] == 0

    res2 = import_orders_csv(store, ETSY_TEMPLATE_CSV)
    assert res2["imported"] == 0
    assert res2["duplicates"] == 2

    # Import Shopify template CSV
    res3 = import_orders_csv(store, SHOPIFY_TEMPLATE_CSV)
    assert res3["detected_format"] == "shopify"
    assert res3["imported"] == 2

    # Windows-1254 Turkish CSV decoding
    tr_bytes = "order_id,shop,sku,qty,gross_amount\nTR-1,Direct,ÇANTA-Ş,1,120.00\n".encode("cp1254")
    decoded = decode_csv_bytes(tr_bytes)
    assert "ÇANTA-Ş" in decoded

    # Export ledger CSV
    exported = export_orders_csv(store)
    assert "ETSY-20001" in exported and "#1001" in exported

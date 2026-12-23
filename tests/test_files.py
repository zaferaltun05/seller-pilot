from datetime import date
from decimal import Decimal as D
import io
import random
import time
import zipfile

import pytest

from sellerpilot import importer, reports, sample
from sellerpilot.finance import InputError
from sellerpilot.server import texts
from sellerpilot.tables import read_table, write_csv, write_xlsx

ETSY = """Sale Date,Item Name,Buyer,Quantity,Price,Coupon Code,Discount Amount,Order Shipping,Item Total,Currency,Transaction ID,Order ID,SKU
01/15/26,"Mug, blue",x,2,28.00,,3.00,4.50,56.00,USD,1,3001,MUG
01/15/26,Vase,x,1,"1,042.00",,0.00,4.50,42.00,USD,2,3001,
"""
SHOPIFY = """Name,Email,Financial Status,Currency,Subtotal,Shipping,Taxes,Total,Discount Amount,Created at,Lineitem quantity,Lineitem name,Lineitem price,Lineitem sku,Cancelled at,Refunded Amount
#1001,a,partially_refunded,EUR,148.00,5.00,0,153.00,2.00,2026-01-15 10:22:33 -0500,2,Mug,24.00,MUG,,10.00
#1001,a,,,,,,,,2026-01-15 10:22:33 -0500,1,Vase,100.00,VASE,,
#1002,a,voided,EUR,24.00,0.00,0,24.00,0.00,2026-01-16 10:22:33 -0500,1,Mug,24.00,MUG,2026-01-16 11:00:00 -0500,0.00
"""


def orders(data, **options):
    return importer.read_orders(read_table(data if isinstance(data, bytes) else data.encode()), options)


def save(store, found, **rest):
    return store.add_import("file.csv", found["orders"], "Shop", "USD", **rest)


def test_etsy(store):
    found = orders(ETSY)
    assert (found["kind"], found["date_order"], found["decimal"], found["unsure"], found["errors"]) == ("etsy", "mdy", ".", [], [])
    [o] = found["orders"]
    assert (o["date"], o["shipping_charged"], o["discount"]) == ("2026-01-15", D("4.50"), D("3.00"))
    assert [(l["sku"], l["quantity"], l["amount"]) for l in o["lines"]] == [("MUG", 2, D("56.00")), ("Vase", 1, D("1042.00"))]


def test_shopify_keeps_every_line_of_an_order(store):
    found = orders(SHOPIFY)
    assert save(store, found)["added"] == 2
    second, first = store.orders()
    assert second["cancelled"] and not first["cancelled"]
    assert (first["currency"], first["figures"].revenue, first["figures"].refund) == ("EUR", D(48 + 100 - 2 + 5), D(10))


def test_the_same_file_twice_adds_nothing(store):
    trial = save(store, orders(SHOPIFY), trial=True)
    assert trial["added"] == 2 and store.is_empty()
    assert save(store, orders(SHOPIFY)) == trial
    again = save(store, orders(SHOPIFY))
    assert (again["added"], again["skipped"]) == (0, 2)
    assert len(store.imports()) == 1


def test_an_import_can_be_undone(store):
    store.save_shop({"name": "Shop", "currency": "USD"})
    store.save_product({"sku": "MUG", "currency": "USD", "goods": "4"})
    save(store, orders(SHOPIFY))
    store.undo_import(store.imports()[0]["id"])
    assert store.orders() == [] and [p["sku"] for p in store.products()] == ["MUG"]


def test_turkish_excel_csv():
    text = "Sipariş No;Tarih;Ürün;Adet;Birim Fiyat;İndirim;Durum\r\n7;15.01.2026;Çaydanlık ışığı;2;1.234,50;1,5;İptal edildi\r\n"
    for encoding in ("cp1254", "utf-8", "utf-8-sig", "utf-16"):
        found = orders(text.encode(encoding))
        [o] = found["orders"]
        assert (o["lines"][0]["title"], o["lines"][0]["amount"], o["discount"], o["date"], o["cancelled"]) == ("Çaydanlık ışığı", D("2469.00"), D("1.50"), "2026-01-15", True)
        assert found["decimal"] == "," and found["unsure"] == []


def test_guesses_are_named_and_can_be_corrected():
    text = 'Order,Date,SKU,Amount\n1,03/04/2026,A,"1,234"\n'
    found = orders(text)
    assert found["unsure"] == ["decimal", "date_order"]
    assert (found["orders"][0]["lines"][0]["amount"], found["orders"][0]["date"]) == (1234, "2026-04-03")
    found = orders(text, decimal=",", date_order="mdy")
    assert found["unsure"] == []
    assert (found["orders"][0]["lines"][0]["amount"], found["orders"][0]["date"]) == (D("1.23"), "2026-03-04")


def test_unknown_columns_are_asked_for_and_mapped():
    text = "a,b,c,d\n1,2026-01-02,X,5\n"
    assert orders(text)["missing"] == ["number", "date", "sku", "unit_price"]
    found = orders(text, mapping={"number": 0, "date": 1, "sku": 2, "amount": 3})
    assert found["orders"][0]["lines"][0]["amount"] == 5
    for bad in (9, -1, "1", True):
        with pytest.raises(InputError):
            orders(text, mapping={"number": bad})


def test_an_order_with_a_bad_row_is_left_out_and_reported(store):
    found = orders("Order,Date,SKU,Amount\n1,2026-01-02,A,5\n1,2026-01-02,B,NaN\n2,2026-13-02,A,5\n3,2026-01-02,A,5\n,2026-01-02,A,5\n4,2026-01-02,A,-5\n")
    result = save(store, found)
    assert [(e["row"], e["key"]) for e in found["errors"] + result["errors"]] == [(3, "badNumber"), (4, "badDate"), (6, "missingField"), (7, "outOfRange")]
    assert [o["number"] for o in store.orders()] == ["3"]


def test_excel_dates_numbers_and_text():
    data = write_xlsx([("Orders", ["Order number", "Date", "SKU", "Amount", "Note"], [[1001, date(2026, 1, 15), "=1+1", D("1234.50"), "<&\x01\">"]])])
    rows = read_table(data)
    assert rows[1] == (2, [D(1001), "2026-01-15", "=1+1", D("1234.50"), '<&">'])
    [o] = orders(data)["orders"]
    assert (o["number"], o["lines"][0]["sku"], o["lines"][0]["amount"]) == ("1001", "=1+1", D("1234.50"))


def zipped(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr(name, content)
    return out.getvalue()


@pytest.mark.parametrize("data, key", [
    (b"", "emptyFile"),
    (b"\r\n\r\n", "emptyFile"),
    (b"PK\x03\x04broken", "badFile"),
    (zipped({"readme.txt": "x"}), "badFile"),
    (zipped({"xl/workbook.xml": '<!DOCTYPE a [<!ENTITY b "c">]><a>&b;</a>'}), "badFile"),
    (b"\xd0\xcf\x11\xe0" + "EncryptedPackage".encode("utf-16-le"), "protectedFile"),
    (b"\xd0\xcf\x11\xe0 old", "oldExcel"),
    (b'a,b\n1,"2\n', "badLine"),
    (b"a\0b,c\n", "badFile"),
    (b"a" + b"," * 300, "tooManyColumns"),
])
def test_broken_files_are_explained(data, key):
    with pytest.raises(InputError) as e:
        read_table(data)
    assert e.value.key == key


def test_damaged_workbooks_never_crash():
    good = write_xlsx([("a", ["Order", "Date"], [[1, date(2026, 1, 1)]] * 20)])
    random.seed(3)
    for _ in range(300):
        bad = bytearray(good)
        for _ in range(random.randint(1, 8)):
            bad[random.randrange(len(bad))] = random.randrange(256)
        try:
            read_table(bytes(bad))
        except InputError:
            pass


def test_csv_reports_do_not_carry_formulas():
    text = write_csv(["a"], [["=cmd|x"], ["@x"], [D("-1.50")], ["ok"]]).decode("utf-8-sig")
    assert text.splitlines() == ["a", "'=cmd|x", "'@x", "-1.50", "ok"]
    assert write_csv(["a", "b"], [[D("1.50"), "x"]], turkish=True).decode("utf-8-sig") == "a;b\r\n1,50;x\r\n"


@pytest.mark.parametrize("code", ["en", "tr"])
def test_reports_hold_the_same_totals(store, code):
    sample.fill(store)
    found = store.orders()
    data = reports.overview(store, found)
    book = zipfile.ZipFile(io.BytesIO(reports.workbook(data, found, texts(code), "x")))
    names = ["report.summary", "report.byPeriod", "report.byProduct", "report.byShop", "report.orders", "report.rates"]
    assert all(texts(code)[n] in book.read("xl/workbook.xml").decode() for n in names)
    assert f'<v>{data["total"]["profit"]}</v>' in book.read("xl/worksheets/sheet1.xml").decode()
    rows = read_table(reports.orders_csv(found, texts(code)))
    assert len(rows) == len(found) + 1
    at = rows[0][1].index(texts(code)["col.base_profit"])
    assert sum(D(r[at].replace(",", ".")) for _, r in rows[1:]) == D(data["total"]["profit"])
    pdf = reports.report_pdf(data, texts(code), "Mağaza (ışık) \\ 漢")
    assert pdf.startswith(b"%PDF-1.4") and pdf.endswith(b"%%EOF\n")


def test_pdf_of_an_empty_ledger(store):
    assert reports.report_pdf(reports.overview(store, []), texts("en"), "all").startswith(b"%PDF")


def test_fifty_thousand_orders(store):
    rows = [[f"N{i}", date(2024 + i % 3, 1 + i % 12, 1 + i % 28), f"SKU{i % 300}", f"Product {i % 300}", 1 + i % 3, D(i % 90 + 10)] for i in range(50_000)]
    data = write_csv(["Order", "Date", "SKU", "Product", "Quantity", "Unit price"], rows)
    begin = time.perf_counter()
    result = save(store, orders(data))
    imported = time.perf_counter()
    found = store.orders()
    calculated = time.perf_counter()
    total = reports.overview(store, found)["total"]
    shown = time.perf_counter()
    assert result["added"] == total["orders"] == 50_000
    print(f"import {imported - begin:.1f} s, calculation {calculated - imported:.1f} s, overview {shown - calculated:.2f} s")
    # The targets are 20 s, 3 s and 0.5 s on a normal computer. Shared test machines get three times as long.
    assert imported - begin < 60 and calculated - imported < 9 and shown - calculated < 1.5

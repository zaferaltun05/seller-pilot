"""Turns the rows of a shop export into orders. Guesses are returned, so the page can show them before saving."""
from __future__ import annotations

from collections import Counter
from datetime import date
from decimal import Decimal
import re
from typing import Any
import unicodedata

from .finance import ZERO, InputError, cents, decimal_sign, money, whole
from .store import key
from .tables import Cell

FIELDS = ("number", "date", "sku", "title", "quantity", "unit_price", "amount", "discount", "shipping_charged", "refund", "currency", "status")
MONEY = ("unit_price", "amount", "discount", "shipping_charged", "refund")

# Column names of the exports, best match first. They were written from memory of the public formats.
NAMES = {
    "etsy": {
        "number": ["order id"], "date": ["sale date"], "sku": ["sku"], "title": ["item name"], "quantity": ["quantity"], "unit_price": ["price"], "amount": [],
        "discount": ["discount amount"], "shipping_charged": ["order shipping"], "refund": [], "currency": ["currency"], "status": [],
    },
    "shopify": {
        "number": ["name"], "date": ["created at"], "sku": ["lineitem sku"], "title": ["lineitem name"], "quantity": ["lineitem quantity"], "unit_price": ["lineitem price"], "amount": [],
        "discount": ["discount amount"], "shipping_charged": ["shipping"], "refund": ["refunded amount"], "currency": ["currency"], "status": ["cancelled at", "financial status"],
    },
    "table": {
        "number": ["order number", "order id", "order no", "order", "siparis no", "siparis numarasi", "siparis"],
        "date": ["date", "order date", "sale date", "tarih", "siparis tarihi"],
        "sku": ["sku", "stock code", "stok kodu", "urun kodu", "barkod"],
        "title": ["product", "title", "item name", "product name", "urun", "urun adi", "ad"],
        "quantity": ["quantity", "qty", "adet", "miktar"],
        "unit_price": ["unit price", "price", "birim fiyat", "birim fiyati", "fiyat"],
        "amount": ["amount", "line total", "item total", "total", "gross amount", "tutar", "satir tutari", "toplam"],
        "discount": ["discount", "discount amount", "indirim", "indirim tutari"],
        "shipping_charged": ["shipping", "shipping charged", "kargo", "kargo ucreti", "alinan kargo"],
        "refund": ["refund", "refunded amount", "iade", "iade tutari"],
        "currency": ["currency", "para birimi", "doviz"],
        "status": ["status", "order status", "durum", "siparis durumu"],
    },
}
CANCELLED = re.compile(r"cancel|void|iptal")
TEMPLATE = ["Order number", "Date", "SKU", "Product", "Quantity", "Unit price", "Discount", "Shipping", "Refund", "Currency", "Status"]


def plain(text: object) -> str:
    """Lower case without accents, so "Sipariş No" and "SIPARIS NO" are the same."""
    text = unicodedata.normalize("NFD", str(text).replace("İ", "i").replace("ı", "i").lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if not unicodedata.combining(c))).strip()


def show(cell: Cell) -> str:
    return format(cell, "f") if isinstance(cell, Decimal) else cell


def guess_mapping(header: list[Cell]) -> tuple[str, dict[str, int | None]]:
    names = [plain(show(h)) for h in header]
    kind = "etsy" if {"order id", "item name", "sale date"} <= {*names} else "shopify" if {"name", "lineitem name"} <= {*names} else "table"
    return kind, {field: next((names.index(n) for n in options if n in names), None) for field, options in NAMES[kind].items()}


def parse_date(cell: Cell, order: str) -> str:
    text = show(cell).strip()
    if m := re.match(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)", text):
        y, mo, d = map(int, m.groups())
    elif m := re.match(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?!\d)", text):
        a, b, y = map(int, m.groups())
        y += 2000 if y < 100 else 0
        d, mo = (a, b) if order == "dmy" else (b, a)
    else:
        raise InputError("badDate", text)
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        raise InputError("badDate", text) from None


def guess_date_order(cells: list[Cell], kind: str) -> tuple[str, bool]:
    """The order of day and month, and whether the file proves it."""
    pairs = [(int(m[1]), int(m[2])) for c in cells if (m := re.match(r"(\d{1,2})[-/.](\d{1,2})[-/.]\d", show(c)))]
    if not pairs or any(a > 12 for a, _ in pairs):
        return "dmy", True
    if any(b > 12 for _, b in pairs):
        return "mdy", True
    return "mdy" if kind != "table" else "dmy", False


def guess_decimal(cells: list[Cell]) -> tuple[str, bool]:
    texts = [re.sub(r"[^\d.,]", "", c) for c in cells if isinstance(c, str)]
    votes = Counter(s for t in texts if (s := decimal_sign(t)))
    if votes:
        return votes.most_common(1)[0][0], len(votes) == 1
    # Only amounts like "1,234" are left. Three places are unusual for money, so the sign separates thousands.
    signs = Counter(c for t in texts for c in t if c in ".,")
    return ("," if signs and signs.most_common(1)[0][0] == "." else "."), not signs


def read_orders(table: list[tuple[int, list[Cell]]], options: dict[str, Any]) -> dict[str, Any]:
    """`options` holds the corrections of the user: mapping, decimal, date_order. Missing ones are guessed."""
    header, rows = table[0][1], table[1:]
    kind, mapping = guess_mapping(header)
    for field, column in (options.get("mapping") or {}).items():
        if field in FIELDS:
            if column is not None and (type(column) is not int or not 0 <= column < len(header)):
                raise InputError("outOfRange", field)
            mapping[field] = column

    def column(field: str) -> list[Cell]:
        i = mapping[field]
        return [r[i] for _, r in rows if i < len(r) and r[i] != ""] if i is not None else []

    decimal, decimal_sure = guess_decimal([c for f in MONEY for c in column(f)])
    date_order, date_sure = guess_date_order(column("date"), kind)
    if options.get("decimal") in (",", "."):
        decimal, decimal_sure = options["decimal"], True
    if options.get("date_order") in ("dmy", "mdy"):
        date_order, date_sure = options["date_order"], True
    result = {
        "kind": kind, "headers": [show(h) for h in header], "mapping": mapping, "decimal": decimal, "date_order": date_order,
        "unsure": [k for k, sure in (("decimal", decimal_sure), ("date_order", date_sure)) if not sure],
        "missing": [f for f in ("number", "date") if mapping[f] is None], "orders": [], "errors": [], "rows": len(rows),
    }
    if mapping["sku"] is None and mapping["title"] is None:
        result["missing"].append("sku")
    if mapping["unit_price"] is None and mapping["amount"] is None:
        result["missing"].append("unit_price")
    if result["missing"]:
        return result

    orders: dict[str, dict[str, Any]] = {}
    broken: set[str] = set()
    for line, row in rows:

        def get(field: str) -> Cell:
            i = mapping[field]
            return row[i] if i is not None and i < len(row) else ""

        def amount(field: str) -> Decimal | None:
            cell = get(field)
            return None if cell == "" else money(cell, decimal, negative=True)

        name = show(get("number")).strip()
        same = key(name)
        try:
            if not name:
                raise InputError("missingField", "number")
            order = orders.setdefault(same, {"row": line, "number": name, "date": "", "currency": "", "cancelled": False, "lines": [], "discount": ZERO, "shipping_charged": None, "refund": None})
            order["date"] = order["date"] or (parse_date(get("date"), date_order) if get("date") != "" else "")
            order["currency"] = order["currency"] or show(get("currency")).strip().upper()
            status = plain(show(get("status")))
            # Shopify writes the time of the cancellation, other files write a word.
            order["cancelled"] = order["cancelled"] or bool(CANCELLED.search(status) or re.match(r"\d{4} \d\d \d\d", status))
            order["discount"] += abs(amount("discount") or ZERO)
            for field in ("shipping_charged", "refund"):
                if order[field] is None:
                    order[field] = amount(field)
            title = show(get("title")).strip()
            sku = show(get("sku")).strip() or title
            if not sku:
                raise InputError("missingField", "sku")
            quantity = whole(show(get("quantity")) or 1, minimum=1)
            total, each = amount("amount"), amount("unit_price")
            if each is not None:
                total = cents(each * quantity)
            if total is None:
                raise InputError("missingField", "unit_price")
            order["lines"].append({"sku": sku[:200], "title": (title or sku)[:200], "quantity": quantity, "amount": total})
        except InputError as e:
            broken.add(same)
            result["errors"].append({"row": line, "key": e.key, "detail": e.detail})
    for same, order in orders.items():
        if same in broken:
            continue
        if not order["date"]:
            result["errors"].append({"row": order["row"], "key": "missingField", "detail": "date"})
            continue
        order["shipping_charged"] = order["shipping_charged"] or ZERO
        order["refund"] = abs(order["refund"] or ZERO)
        result["orders"].append(order)
    return result

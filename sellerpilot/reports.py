"""Totals for the overview and the files made from them. Every table adds up to the same total."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Iterable

from .finance import PARTS, ZERO, Figures, split
from .pdf import EDGE, HEIGHT, WIDTH, Pdf, fit
from .store import Store
from .tables import write_csv, write_xlsx

Order = dict[str, Any]
PROBLEMS = ("missingCost", "missingRate", "missingRule")
COSTS = PARTS[2:]


def select(store: Store, *, shop: str = "", first: str = "", last: str = "", search: str = "", problem: str = "") -> list[Order]:
    shop, search = shop.lower(), search.strip().lower()
    result = []
    for o in store.orders():
        if (shop and o["shop"].lower() != shop) or (first and o["date"] < first) or (last and o["date"] > last):
            continue
        if (problem == "cancelled" and not o["cancelled"]) or (problem == "loss" and o["figures"].profit >= 0) or (problem in PROBLEMS and problem not in o["problems"]):
            continue
        if search and not (search in o["number"].lower() or search in o["note"].lower() or any(search in l["sku"].lower() or search in l["title"].lower() for l in o["lines"])):
            continue
        result.append(o)
    return result


def add(figures: Iterable[Figures]) -> Figures:
    columns = list(zip(*figures)) or [()] * len(PARTS)
    return Figures(*(sum(column, ZERO) for column in columns))


def by_line(order: Order) -> list[Figures]:
    """What each line brought: goods are known per line, everything else is shared by the line amounts."""
    base: Figures = order["base"]
    if len(order["lines"]) == 1:
        return [base]
    amounts = [Decimal(l["amount"]) for l in order["lines"]]
    goods = [l["goods"] for l in order["lines"]]
    columns = [split(value, goods if name in ("goods", "customs") else amounts) for name, value in zip(PARTS, base)]
    return [Figures(*values) for values in zip(*columns)]


def buckets(first: str, last: str) -> tuple[str, list[str]]:
    """Days, months or years between two dates without gaps. A key is the beginning of the ISO date."""
    a, b = date.fromisoformat(first), date.fromisoformat(last)
    if (b - a).days < 45:
        return "day", [(a + timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]
    months = range(a.year * 12 + a.month - 1, b.year * 12 + b.month)
    if len(months) <= 36:
        return "month", [f"{m // 12:04}-{m % 12 + 1:02}" for m in months]
    return "year", [str(y) for y in range(a.year, b.year + 1)]


def overview(store: Store, orders: list[Order]) -> dict[str, Any]:
    active = [o for o in orders if not o["cancelled"]]
    counted = [o for o in active if o["base"] is not None]
    dates = [o["date"] for o in counted]
    unit, keys = buckets(min(dates), max(dates)) if dates else ("month", [])
    length = {"day": 10, "month": 7, "year": 4}[unit]

    periods, shops, products = defaultdict(list), defaultdict(list), defaultdict(list)
    names: dict[str, list] = {}
    for o in counted:
        periods[o["date"][:length]].append(o["base"])
        shops[o["shop"]].append(o["base"])
        for line, figures in zip(o["lines"], by_line(o)):
            products[line["sku"]].append(figures)
            names.setdefault(line["sku"], [line["title"], 0])[1] += line["quantity"] - line["returned"]

    def table(groups: dict[str, list[Figures]]) -> list[dict[str, Any]]:
        rows = [{"name": k, "orders": len(v)} | add(v).texts() for k, v in groups.items()]
        return sorted(rows, key=lambda r: (-Decimal(r["profit"]), r["name"]))

    by_period = {r["name"]: r for r in table(periods)}
    nothing = add([]).texts() | {"orders": 0}
    rates: dict[tuple[str, str, str], int] = defaultdict(int)
    for o in active:
        for used in o["rates"]:
            rates[used] += 1
    return {
        "currency": store.settings()["currency"],
        "total": add(o["base"] for o in counted).texts() | {"orders": len(counted)},
        "cancelled": len(orders) - len(active),
        "excluded": len(active) - len(counted),
        "problems": {p: sum(p in o["problems"] for o in active) for p in PROBLEMS},
        "unit": unit,
        "periods": [by_period.get(k) or nothing | {"name": k} for k in keys],
        "shops": table(shops),
        "products": [r | {"title": names[r["name"]][0], "quantity": names[r["name"]][1]} for r in table(products)],
        "rates": [{"pair": p, "date": d, "rate": r, "orders": n} for (p, d, r), n in sorted(rates.items())],
    }


# ---- files ------------------------------------------------------------------------------------------

COLUMNS = ("shop", "number", "date", "products", "quantity", "currency", *PARTS, "profit", "rate", "base_revenue", "base_profit", "state")


def order_rows(orders: list[Order], t: dict[str, str]) -> Iterable[list]:
    for o in orders:
        figures: Figures = o["figures"]
        base: Figures | None = o["base"]
        state = [t["state.cancelled"]] if o["cancelled"] else [t[f"problem.{p}"] for p in o["problems"]]
        rate = o["base_rate"].quantize(Decimal("0.000001")) if o["base_rate"] is not None else None
        yield [
            o["shop"], o["number"], date.fromisoformat(o["date"]), ", ".join(l["title"] for l in o["lines"]), sum(l["quantity"] for l in o["lines"]), o["currency"],
            *figures, figures.profit, rate, base.revenue if base else None, base.profit if base else None, "; ".join(state),
        ]


def orders_csv(orders: list[Order], t: dict[str, str]) -> bytes:
    return write_csv([t[f"col.{c}"] for c in COLUMNS], order_rows(orders, t), turkish=t["code"] == "tr")


def workbook(data: dict[str, Any], orders: list[Order], t: dict[str, str], scope: str) -> bytes:
    money = ("orders", *PARTS, "profit")
    total = data["total"]

    def rows(table: list[dict[str, Any]], *extra: str) -> list[list]:
        # An order can hold several products, so the number of orders does not add up there.
        end = total | {"name": t["report.total"]} | ({"orders": None} if extra else {})
        return [[r["name"], *(r.get(e) for e in extra), *(r[c] if c == "orders" else Decimal(r[c]) for c in money)] for r in [*table, end]]

    heads = [t[f"col.{c}"] for c in money]
    summary = [
        [t["report.scope"], scope], [t["report.currency"], data["currency"]], [t["report.made"], date.today()], [t["col.orders"], total["orders"]],
        *([t[f"col.{p}"], Decimal(total[p])] for p in (*PARTS, "profit")),
        [t["report.margin"], Decimal(total["margin"])], [t["report.cancelled"], data["cancelled"]], [t["report.excluded"], data["excluded"]],
        *([t[f"problem.{p}"], data["problems"][p]] for p in PROBLEMS),
        [t["report.note"], t["report.notOfficial"]],
    ]
    return write_xlsx([
        (t["report.summary"], [t["report.item"], t["report.value"]], summary),
        (t["report.byPeriod"], [t["report.period"], *heads], rows(data["periods"])),
        (t["report.byProduct"], [t["col.sku"], t["col.title"], t["col.quantity"], *heads], rows(data["products"], "title", "quantity")),
        (t["report.byShop"], [t["col.shop"], *heads], rows(data["shops"])),
        (t["report.orders"], [t[f"col.{c}"] for c in COLUMNS], order_rows(orders, t)),
        (t["report.rates"], [t["report.pair"], t["col.date"], t["col.rate"], t["col.orders"]], [[r["pair"], date.fromisoformat(r["date"]), Decimal(r["rate"]).quantize(Decimal("0.000001")), r["orders"]] for r in data["rates"]]),
    ])


def report_pdf(data: dict[str, Any], t: dict[str, str], scope: str) -> bytes:
    turkish = t["code"] == "tr"

    def show(value: object) -> str:
        text = f"{Decimal(value):,.2f}"
        return text.translate(str.maketrans(",.", ".,")) if turkish else text

    total = data["total"]
    pdf = Pdf(f"SellerPilot - {t['report.title']}", f"SellerPilot - {t['report.title']} - {date.today().isoformat()}")
    pdf.text(EDGE, HEIGHT - EDGE - 16, t["report.title"], 20, bold=True)
    pdf.text(EDGE, HEIGHT - EDGE - 34, fit(scope, WIDTH - 2 * EDGE, 10), 10)
    pdf.text(EDGE, HEIGHT - EDGE - 48, f"{t['report.currency']}: {data['currency']}", 10)
    pdf.y = HEIGHT - EDGE - 48

    pdf.heading(t["report.summary"])
    lines = [[t["col.revenue"], show(total["revenue"])], *([t[f"col.{p}"], show(-Decimal(total[p]))] for p in PARTS[1:]), [t["col.profit"], show(total["profit"])]]
    pdf.table([t["report.item"], data["currency"]], lines, [3, 1], last_bold=True)
    pdf.y -= 8
    share = f"%{show(total['margin'])}" if turkish else f"{show(total['margin'])}%"
    pdf.paragraph(f"{t['kpi.margin']}: {share}. {t['col.orders']}: {total['orders']}. {t['report.cancelled']}: {data['cancelled']}.")
    if data["excluded"]:
        pdf.paragraph(f"{t['report.excluded']}: {data['excluded']}")
    for p in PROBLEMS:
        if data["problems"][p]:
            pdf.paragraph(f"{t[f'problem.{p}']}: {data['problems'][p]}")

    head = [t[f"col.{c}"] for c in ("orders", "revenue", "refund", "costs", "profit")]

    def row(name: str, r: dict[str, Any]) -> list[str]:
        return [name, str(r["orders"]), show(r["revenue"]), show(r["refund"]), show(sum(Decimal(r[p]) for p in COSTS)), show(r["profit"])]

    for key, first, table in (("report.byPeriod", "report.period", data["periods"]), ("report.byProduct", "col.title", data["products"]), ("report.byShop", "col.shop", data["shops"])):
        if not table:
            continue
        rows = [row(r.get("title", r["name"]), r) for r in table[:200]]
        if rest := table[200:]:  # the Excel file has all of them
            rows.append(row(f"{t['report.others']} ({len(rest)})", {p: str(sum(Decimal(r[p]) for r in rest)) for p in (*PARTS, "profit")} | {"orders": sum(r["orders"] for r in rest)}))
        end = row(t["report.total"], total)
        if key == "report.byProduct":  # an order can hold several products
            end[1] = ""
        pdf.heading(t[key])
        pdf.table([t[first], *head], [*rows, end], [2.6, 0.9, 1.2, 1, 1.2, 1.2], last_bold=True)
    if data["rates"]:
        pdf.heading(t["report.rates"])
        rows = [[r["pair"], r["date"], r["rate"].replace(".", ",") if turkish else r["rate"], str(r["orders"])] for r in data["rates"]]
        pdf.table([t["report.pair"], t["col.date"], t["col.rate"], t["col.orders"]], rows, [1, 1, 1, 1])
    pdf.y -= 10
    pdf.paragraph(t["report.notOfficial"], 8)
    return pdf.bytes()

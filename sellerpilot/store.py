"""The ledger: one SQLite file. Profit is never stored; it is calculated from the entries that belong to its date."""
from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
import re
import sqlite3
import threading
from typing import Any, Iterator

from .finance import HUNDRED, NOTHING, ZERO, InputError, Rule, cents, money, number, order_figures, share, whole

APPLICATION = 0x53504C54  # "SPLT"
FORMAT = 1
KEEP_BACKUPS = 10

SCHEMA = """
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE shops (name TEXT PRIMARY KEY COLLATE NOCASE, currency TEXT NOT NULL);
CREATE TABLE products (
    sku TEXT PRIMARY KEY COLLATE NOCASE, title TEXT NOT NULL, currency TEXT NOT NULL, price TEXT NOT NULL,
    track_stock INTEGER NOT NULL, low_stock INTEGER NOT NULL
);
CREATE TABLE costs (
    sku TEXT NOT NULL COLLATE NOCASE REFERENCES products(sku) ON DELETE CASCADE ON UPDATE CASCADE,
    valid_from TEXT NOT NULL, goods TEXT NOT NULL, shipping TEXT NOT NULL, PRIMARY KEY (sku, valid_from)
);
CREATE TABLE imports (id INTEGER PRIMARY KEY, file TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY, shop TEXT NOT NULL COLLATE NOCASE REFERENCES shops(name) ON UPDATE CASCADE, number TEXT NOT NULL COLLATE NOCASE,
    date TEXT NOT NULL, currency TEXT NOT NULL, cancelled INTEGER NOT NULL,
    discount TEXT NOT NULL, shipping_charged TEXT NOT NULL, shipping_cost TEXT, ads TEXT NOT NULL,
    refund TEXT NOT NULL, fee_returned TEXT NOT NULL, note TEXT NOT NULL,
    import_id INTEGER REFERENCES imports(id) ON DELETE CASCADE, UNIQUE (shop, number)
);
CREATE TABLE lines (
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE, position INTEGER NOT NULL,
    sku TEXT NOT NULL COLLATE NOCASE REFERENCES products(sku) ON UPDATE CASCADE,
    quantity INTEGER NOT NULL, amount TEXT NOT NULL, returned INTEGER NOT NULL, PRIMARY KEY (order_id, position)
);
CREATE INDEX lines_sku ON lines(sku);
CREATE TABLE stock (id INTEGER PRIMARY KEY, sku TEXT NOT NULL COLLATE NOCASE REFERENCES products(sku) ON DELETE CASCADE ON UPDATE CASCADE, date TEXT NOT NULL, change INTEGER NOT NULL, reason TEXT NOT NULL);
CREATE INDEX stock_sku ON stock(sku, date);
CREATE TABLE rules (
    id INTEGER PRIMARY KEY, shop TEXT NOT NULL COLLATE NOCASE REFERENCES shops(name) ON DELETE CASCADE ON UPDATE CASCADE, valid_from TEXT NOT NULL,
    percent TEXT NOT NULL, fixed TEXT NOT NULL, minimum TEXT NOT NULL, tax_percent TEXT NOT NULL, customs_percent TEXT NOT NULL,
    note TEXT NOT NULL, UNIQUE (shop, valid_from)
);
CREATE TABLE ads (id INTEGER PRIMARY KEY, shop TEXT NOT NULL COLLATE NOCASE REFERENCES shops(name) ON DELETE CASCADE ON UPDATE CASCADE, first TEXT NOT NULL, last TEXT NOT NULL, amount TEXT NOT NULL, note TEXT NOT NULL);
CREATE TABLE rates (id INTEGER PRIMARY KEY, date TEXT NOT NULL, source TEXT NOT NULL, target TEXT NOT NULL, rate TEXT NOT NULL, note TEXT NOT NULL, UNIQUE (date, source, target));
"""
# The first stock entry says how many pieces there were on that day. Older sales are already part of it.
COUNTS = "NOT cancelled AND orders.date >= (SELECT min(date) FROM stock WHERE stock.sku = lines.sku)"
SETTINGS = {"currency": "USD", "divisor": "5000", "language": "", "theme": "auto"}


LOWER = {c: c + 32 for c in range(65, 91)}


class Trial(Exception):
    pass


def text(value: object, key: str, *, required: bool = True, longest: int = 200) -> str:
    result = re.sub(r"[\x00-\x1f\x7f]+", " ", str(value if value is not None else "")).strip()
    if required and not result:
        raise InputError("missingField", key)
    if len(result) > longest:
        raise InputError("tooLong", key)
    return result


def key(name: str) -> str:
    """The database compares names without regard to the case of A to Z, so this does the same."""
    return name.translate(LOWER)


def day(value: object) -> str:
    try:
        found = date.fromisoformat(str(value))
    except ValueError:
        raise InputError("badDate", value) from None
    if not 1990 <= found.year <= 2100 or str(value) != found.isoformat():
        raise InputError("badDate", value)
    return found.isoformat()


def currency(value: object) -> str:
    code = str(value or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", code):
        raise InputError("badCurrency", value)
    return code


def latest(entries: list[tuple[str, Any]], at: str) -> Any | None:
    """The entry that is valid on a day. `entries` are sorted by date."""
    found = None
    for start, value in entries:
        if start > at:
            break
        found = value
    return found


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self._computed: list[dict[str, Any]] | None = None
        self._seen = 0
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        try:
            if self.db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]:
                check_ledger(self.db)
            self.db.execute("PRAGMA journal_mode = WAL")
            self.db.execute("PRAGMA foreign_keys = ON")
            if not self.db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]:
                self.db.executescript(f"BEGIN; {SCHEMA} PRAGMA application_id = {APPLICATION}; PRAGMA user_version = {FORMAT}; COMMIT;")
        except BaseException:
            self.db.close()
            raise

    def close(self) -> None:
        with self.lock:
            self.db.close()

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """All or nothing."""
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                yield self.db
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
            self.db.execute("COMMIT")
            self._computed = None

    def rows(self, sql: str, *values: object) -> list[dict[str, Any]]:
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, values)]

    # ---- settings, shops ----------------------------------------------------------------------------

    def settings(self) -> dict[str, str]:
        return SETTINGS | {r["key"]: r["value"] for r in self.rows("SELECT * FROM settings")}

    def set_settings(self, data: dict[str, Any]) -> None:
        rules = {
            "currency": currency,
            "divisor": lambda v: str(number(v, minimum=Decimal(1))),
            "language": lambda v: v if v in ("en", "tr") else "",
            "theme": lambda v: v if v in ("light", "dark") else "auto",
        }
        with self.write() as db:
            for key, value in data.items():
                if key not in rules:
                    raise InputError("missingField", key)
                db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, rules[key](value)))

    def mark_sample(self) -> None:
        with self.write() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES ('sample', '1')")

    def is_empty(self) -> bool:
        return not self.rows("SELECT 1 FROM shops UNION ALL SELECT 1 FROM products LIMIT 1")

    def save_shop(self, data: dict[str, Any]) -> None:
        old, name, code = data.get("old"), text(data.get("name"), "name", longest=60), currency(data.get("currency"))
        with self.write() as db:
            taken = db.execute("SELECT name FROM shops WHERE name = ?", (name,)).fetchone()
            if taken and (not old or key(taken["name"]) != key(str(old))):
                raise InputError("exists", name)
            if old:
                db.execute("UPDATE shops SET name = ?, currency = ? WHERE name = ?", (name, code, old))
            else:
                db.execute("INSERT INTO shops VALUES (?, ?)", (name, code))

    def delete_shop(self, name: str) -> None:
        with self.write() as db:
            if db.execute("SELECT 1 FROM orders WHERE shop = ? LIMIT 1", (name,)).fetchone():
                raise InputError("shopInUse", name)
            db.execute("DELETE FROM shops WHERE name = ?", (name,))

    # ---- products and stock -------------------------------------------------------------------------

    def products(self) -> list[dict[str, Any]]:
        with self.lock:
            costs = defaultdict(list)
            for r in self.db.execute("SELECT * FROM costs ORDER BY valid_from"):
                costs[key(r["sku"])].append({"valid_from": r["valid_from"], "goods": r["goods"], "shipping": r["shipping"]})
            moved = {key(r[0]): r[1] for r in self.db.execute("SELECT sku, sum(change) FROM stock GROUP BY sku COLLATE NOCASE")}
            sold = {key(r[0]): r[1] for r in self.db.execute(f"SELECT sku, sum(quantity - returned) FROM lines JOIN orders ON id = order_id WHERE {COUNTS} GROUP BY sku COLLATE NOCASE")}
            result = self.rows("SELECT * FROM products ORDER BY sku COLLATE NOCASE")
        today = date.today().isoformat()
        for p in result:
            name = key(p["sku"])
            p["costs"] = costs[name]
            p["cost"] = latest([(c["valid_from"], c) for c in p["costs"]], today)
            p["stock"] = moved.get(name, 0) - sold.get(name, 0)
            p["track_stock"] = bool(p["track_stock"])
            p["low"] = p["track_stock"] and p["stock"] <= p["low_stock"]
        return result

    def save_product(self, data: dict[str, Any]) -> None:
        old, sku = data.get("old"), text(data.get("sku"), "sku")
        values = (sku, text(data.get("title") or sku, "title"), currency(data.get("currency")), str(money(data.get("price") or 0)), int(bool(data.get("track_stock", True))), whole(data.get("low_stock") or 0))
        has_cost = str(data.get("goods") or "").strip() != ""
        with self.write() as db:
            taken = db.execute("SELECT sku FROM products WHERE sku = ?", (sku,)).fetchone()
            if taken and (not old or key(taken["sku"]) != key(str(old))):
                raise InputError("exists", sku)
            if old:
                db.execute("UPDATE products SET sku = ?, title = ?, currency = ?, price = ?, track_stock = ?, low_stock = ? WHERE sku = ?", (*values, old))
            else:
                db.execute("INSERT INTO products VALUES (?, ?, ?, ?, ?, ?)", values)
                if start := whole(data.get("stock") or 0):
                    db.execute("INSERT INTO stock (sku, date, change, reason) VALUES (?, ?, ?, 'start')", (sku, day(data.get("stock_date") or date.today().isoformat()), start))
            if has_cost:
                since = day(data.get("valid_from") or "1990-01-01")
                db.execute("INSERT OR REPLACE INTO costs VALUES (?, ?, ?, ?)", (sku, since, str(money(data["goods"])), str(money(data.get("shipping") or 0))))

    def delete_cost(self, sku: str, valid_from: str) -> None:
        with self.write() as db:
            db.execute("DELETE FROM costs WHERE sku = ? AND valid_from = ?", (sku, valid_from))

    def delete_product(self, sku: str) -> None:
        with self.write() as db:
            if db.execute("SELECT 1 FROM lines WHERE sku = ? LIMIT 1", (sku,)).fetchone():
                raise InputError("productInUse", sku)
            db.execute("DELETE FROM products WHERE sku = ?", (sku,))

    def change_stock(self, sku: str, change: object, reason: object, at: object = None) -> None:
        amount = number(change, minimum=None)
        if amount != amount.to_integral_value() or amount == 0:
            raise InputError("notWhole", change)
        with self.write() as db:
            product = next((p for p in self.products() if key(p["sku"]) == key(sku)), None)
            if product is None:
                raise InputError("notFound", sku)
            # A sale that really happened is always recorded; a correction by hand cannot go below zero.
            if amount < 0 and product["stock"] + amount < 0:
                raise InputError("negativeStock", product["stock"])
            db.execute("INSERT INTO stock (sku, date, change, reason) VALUES (?, ?, ?, ?)", (product["sku"], day(at or date.today().isoformat()), int(amount), text(reason, "reason", required=False)))

    def stock_history(self, sku: str) -> list[dict[str, Any]]:
        return self.rows(
            f"""SELECT date, change, reason, '' AS number FROM stock WHERE sku = ?1
               UNION ALL SELECT date, returned - quantity, 'order', shop || ' ' || number FROM lines JOIN orders ON id = order_id WHERE sku = ?1 AND {COUNTS}
               ORDER BY date DESC LIMIT 200""", sku)

    # ---- orders -------------------------------------------------------------------------------------

    def save_order(self, data: dict[str, Any]) -> int:
        with self.write() as db:
            return self._save_order(db, data)

    def _save_order(self, db: sqlite3.Connection, data: dict[str, Any], import_id: int | None = None) -> int:
        shop_name = text(data.get("shop"), "shop", longest=60)
        shop = db.execute("SELECT * FROM shops WHERE name = ?", (shop_name,)).fetchone()
        if shop is None:
            raise InputError("notFound", shop_name)
        number_ = text(data.get("number"), "number", longest=80)
        lines = []
        for line in data.get("lines") or []:
            quantity = whole(line.get("quantity", 1), minimum=1)
            returned = whole(line.get("returned") or 0)
            if returned > quantity:
                raise InputError("returnedTooMany", line.get("sku"))
            sku = text(line.get("sku"), "sku")
            known = db.execute("SELECT sku FROM products WHERE sku = ?", (sku,)).fetchone()
            if known is None:
                raise InputError("notFound", sku)
            lines.append((known["sku"], quantity, money(line.get("amount") or 0), returned))
        if not lines:
            raise InputError("missingField", "lines")
        own_shipping = str(data.get("shipping_cost") if data.get("shipping_cost") is not None else "").strip()
        discount, charged, refund, fee_returned = (money(data.get(k) or 0) for k in ("discount", "shipping_charged", "refund", "fee_returned"))
        revenue = sum((l[2] for l in lines), ZERO) - discount + charged
        if revenue < 0:
            raise InputError("discountTooLarge", discount)
        if refund > revenue:
            raise InputError("refundTooLarge", refund)
        if fee_returned > revenue:
            raise InputError("feeTooLarge", fee_returned)
        values = (shop["name"], number_, day(data.get("date")), currency(data.get("currency") or shop["currency"]), int(bool(data.get("cancelled"))), str(discount), str(charged), str(money(own_shipping)) if own_shipping else None, str(money(data.get("ads") or 0)), str(refund), str(fee_returned), text(data.get("note"), "note", required=False, longest=1000))
        identity = data.get("id")
        if db.execute("SELECT 1 FROM orders WHERE shop = ? AND number = ? AND id IS NOT ?", (shop["name"], number_, identity)).fetchone():
            raise InputError("duplicateOrder", number_)
        if identity:
            changed = db.execute("UPDATE orders SET shop=?, number=?, date=?, currency=?, cancelled=?, discount=?, shipping_charged=?, shipping_cost=?, ads=?, refund=?, fee_returned=?, note=? WHERE id=?", (*values, identity))
            if not changed.rowcount:
                raise InputError("notFound", identity)
            db.execute("DELETE FROM lines WHERE order_id = ?", (identity,))
        else:
            identity = db.execute("INSERT INTO orders (shop, number, date, currency, cancelled, discount, shipping_charged, shipping_cost, ads, refund, fee_returned, note, import_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (*values, import_id)).lastrowid
        db.executemany("INSERT INTO lines VALUES (?, ?, ?, ?, ?, ?)", [(identity, i, sku, q, str(a), r) for i, (sku, q, a, r) in enumerate(lines)])
        return identity

    def delete_order(self, identity: int) -> None:
        with self.write() as db:
            db.execute("DELETE FROM orders WHERE id = ?", (identity,))

    def add_import(self, file: str, orders: list[dict[str, Any]], shop: str, code: str, *, trial: bool = False) -> dict[str, Any]:
        """Saves the orders of a file together. Known numbers are skipped, unknown products are created without a cost.

        A trial does exactly the same and takes it back, so the preview cannot promise something else.
        """
        try:
            with self.write() as db:
                result = self._add_import(db, file, orders, shop, code)
                if trial:
                    raise Trial
        except Trial:
            pass
        return result

    def _add_import(self, db: sqlite3.Connection, file: str, orders: list[dict[str, Any]], shop: str, code: str) -> dict[str, Any]:
        shop = text(shop, "shop", longest=60)
        if not db.execute("SELECT 1 FROM shops WHERE name = ?", (shop,)).fetchone():
            db.execute("INSERT INTO shops VALUES (?, ?)", (shop, currency(code)))
        known = {key(r[0]) for r in db.execute("SELECT number FROM orders WHERE shop = ?", (shop,))}
        skus = {key(r[0]) for r in db.execute("SELECT sku FROM products")}
        batch = db.execute("INSERT INTO imports (file, at) VALUES (?, ?)", (text(file, "file", required=False), datetime.now().isoformat(timespec="seconds"))).lastrowid
        added = skipped = created = 0
        errors = []
        for order in orders:
            if key(order["number"]) in known:
                skipped += 1
                continue
            db.execute("SAVEPOINT one")
            new = []
            try:
                for line in order["lines"]:
                    if key(line["sku"]) not in skus:
                        each = cents(line["amount"] / line["quantity"])
                        db.execute("INSERT INTO products VALUES (?, ?, ?, ?, 0, 0)", (text(line["sku"], "sku"), text(line["title"], "title"), currency(order["currency"] or code), str(each)))
                        new.append(key(line["sku"]))
                        skus.add(new[-1])
                self._save_order(db, order | {"shop": shop, "currency": order["currency"] or code}, batch)
                db.execute("RELEASE one")
                added += 1
                created += len(new)
            except InputError as e:
                db.execute("ROLLBACK TO one")
                db.execute("RELEASE one")
                skus.difference_update(new)
                errors.append({"row": order["row"], "key": e.key, "detail": e.detail})
        if not added:
            db.execute("DELETE FROM imports WHERE id = ?", (batch,))
        return {"added": added, "skipped": skipped, "products": created, "errors": errors}

    def imports(self) -> list[dict[str, Any]]:
        return self.rows("SELECT imports.*, count(orders.id) AS orders FROM imports LEFT JOIN orders ON import_id = imports.id GROUP BY imports.id ORDER BY imports.id DESC")

    def undo_import(self, identity: int) -> None:
        """Removes the orders of a file, and the products it created if nothing else uses them."""
        with self.write() as db:
            skus = [r[0] for r in db.execute("SELECT DISTINCT sku FROM lines JOIN orders ON id = order_id WHERE import_id = ?", (identity,))]
            db.execute("DELETE FROM imports WHERE id = ?", (identity,))
            for sku in skus:
                db.execute("DELETE FROM products WHERE sku = ?1 AND NOT track_stock AND NOT EXISTS (SELECT 1 FROM lines WHERE sku = ?1) AND NOT EXISTS (SELECT 1 FROM costs WHERE sku = ?1) AND NOT EXISTS (SELECT 1 FROM stock WHERE sku = ?1)", (sku,))

    # ---- rules, ads, rates --------------------------------------------------------------------------

    def save_rule(self, data: dict[str, Any]) -> None:
        percents = [str(number(data.get(k) or 0, maximum=HUNDRED)) for k in ("percent", "tax_percent", "customs_percent")]
        values = (text(data.get("shop"), "shop"), day(data.get("valid_from") or "1990-01-01"), percents[0], str(money(data.get("fixed") or 0)), str(money(data.get("minimum") or 0)), percents[1], percents[2], text(data.get("note"), "note", required=False, longest=500))
        self._save("rules", "shop, valid_from, percent, fixed, minimum, tax_percent, customs_percent, note", values, data.get("id"))

    def save_ad(self, data: dict[str, Any]) -> None:
        first, last = day(data.get("first")), day(data.get("last"))
        if last < first:
            raise InputError("badPeriod", last)
        self._save("ads", "shop, first, last, amount, note", (text(data.get("shop"), "shop"), first, last, str(money(data.get("amount"))), text(data.get("note"), "note", required=False, longest=500)), data.get("id"))

    def save_rate(self, data: dict[str, Any]) -> None:
        source, target, rate = currency(data.get("source")), currency(data.get("target")), number(data.get("rate"))
        if source == target or rate <= 0:
            raise InputError("badRate", rate)
        self._save("rates", "date, source, target, rate, note", (day(data.get("date")), source, target, str(rate), text(data.get("note"), "note", required=False, longest=500)), data.get("id"))

    def _save(self, table: str, columns: str, values: tuple, identity: object) -> None:
        marks = ", ".join("?" * len(values))
        try:
            with self.write() as db:
                if identity:
                    db.execute(f"UPDATE {table} SET ({columns}) = ({marks}) WHERE id = ?", (*values, identity))
                else:
                    db.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})", values)
        except sqlite3.IntegrityError as e:
            raise InputError("notFound" if "FOREIGN" in str(e) else "exists", values[0]) from None

    def delete_entry(self, table: str, identity: int) -> None:
        if table not in ("rules", "ads", "rates"):
            raise InputError("notFound", table)
        with self.write() as db:
            db.execute(f"DELETE FROM {table} WHERE id = ?", (identity,))

    # ---- calculation --------------------------------------------------------------------------------

    def rule_on(self, shop: str, at: str) -> Rule:
        found = self.rows("SELECT * FROM rules WHERE shop = ? AND valid_from <= ? ORDER BY valid_from DESC LIMIT 1", shop, at)
        return to_rule(found[0]) if found else Rule()

    def orders(self) -> list[dict[str, Any]]:
        """All orders with their figures, newest first. Calculated once after each change."""
        with self.lock:
            # Changes when another program window writes to the same file.
            seen = self.db.execute("PRAGMA data_version").fetchone()[0]
            if self._computed is None or seen != self._seen:
                self._computed, self._seen = self._compute(), seen
            return self._computed

    def _compute(self) -> list[dict[str, Any]]:
        base = self.settings()["currency"]
        costs, rules, rates = defaultdict(list), defaultdict(list), defaultdict(list)
        for r in self.db.execute("SELECT * FROM costs ORDER BY valid_from"):
            costs[key(r["sku"])].append((r["valid_from"], (Decimal(r["goods"]), Decimal(r["shipping"]))))
        for r in self.db.execute("SELECT * FROM rules ORDER BY valid_from"):
            rules[key(r["shop"])].append((r["valid_from"], to_rule(r)))
        for r in self.db.execute("SELECT * FROM rates ORDER BY date"):
            rates[r["source"], r["target"]].append((r["date"], (Decimal(r["rate"]), r["date"], f"{r['source']}/{r['target']}")))
        product_money = {key(r["sku"]): (r["currency"], r["title"]) for r in self.db.execute("SELECT * FROM products")}
        shop_money = {key(r["name"]): r["currency"] for r in self.db.execute("SELECT * FROM shops")}

        used: set[tuple[str, str, str]] = set()  # the rates of the order that is being calculated

        def rate(source: str, target: str, at: str) -> Decimal | None:
            if source == target:
                return Decimal(1)
            found = latest(rates[source, target], at) or latest(rates[target, source], at)
            if found is None:
                return None
            used.add((found[2], found[1], str(found[0])))
            return found[0] if found[2] == f"{source}/{target}" else 1 / found[0]

        lines = defaultdict(list)
        for r in self.db.execute("SELECT * FROM lines ORDER BY order_id, position"):
            lines[r["order_id"]].append(r)
        orders = [dict(r) for r in self.db.execute("SELECT * FROM orders ORDER BY date DESC, id DESC")]

        # Advertising of a period is shared by the orders of the shop in it. The parts give exactly the total again.
        by_shop = defaultdict(list)
        for o in orders:
            if not o["cancelled"]:
                by_shop[key(o["shop"])].append(o)
        shared: dict[int, Decimal] = defaultdict(lambda: ZERO)
        for ad in self.db.execute("SELECT * FROM ads"):
            hit = [o["id"] for o in by_shop[key(ad["shop"])] if ad["first"] <= o["date"] <= ad["last"]]
            for identity, part in zip(hit, share(Decimal(ad["amount"]), len(hit)) if hit else []):
                shared[identity] += part

        for o in orders:
            problems: set[str] = set()
            used = set()

            def convert(amount: Decimal, source: str) -> Decimal:
                if amount == 0 or source == o["currency"]:
                    return amount
                found = rate(source, o["currency"], o["date"])
                if found is None:
                    problems.add("missingRate")
                    return ZERO
                return cents(amount * found)

            goods = shipping = items = ZERO
            o["lines"] = []
            for line in lines[o["id"]]:
                code, title = product_money[key(line["sku"])]
                cost = latest(costs[key(line["sku"])], o["date"])
                amount = Decimal(line["amount"])
                items += amount
                # What comes back can be sold again; what does not come back is lost and stays a cost.
                line_goods = ZERO
                if cost is None:
                    problems.add("missingCost")
                else:
                    line_goods = convert(cost[0] * (line["quantity"] - line["returned"]), code)
                    shipping = max(shipping, convert(cost[1], code))
                goods += line_goods
                o["lines"].append({"sku": line["sku"], "title": title, "quantity": line["quantity"], "amount": line["amount"], "returned": line["returned"], "goods": line_goods})
            if o["shipping_cost"] is not None:
                shipping = Decimal(o["shipping_cost"])
            o["shared_ads"] = str(convert(shared[o["id"]], shop_money[key(o["shop"])]))
            rule = latest(rules[key(o["shop"])], o["date"])
            if rule is None:
                problems.add("missingRule")
            else:  # fixed amounts are in the currency of the shop
                code = shop_money[key(o["shop"])]
                rule = replace(rule, fixed=convert(rule.fixed, code), minimum=convert(rule.minimum, code))
            o["rule"] = rule_texts(rule or Rule())
            figures = NOTHING if o["cancelled"] else order_figures(
                items=items, discount=Decimal(o["discount"]), shipping_charged=Decimal(o["shipping_charged"]), goods=goods, shipping=shipping,
                ads=Decimal(o["ads"]) + Decimal(o["shared_ads"]), refund=Decimal(o["refund"]), fee_returned=Decimal(o["fee_returned"]), rule=rule or Rule())
            to_base = rate(o["currency"], base, o["date"])
            if to_base is None and not o["cancelled"]:
                problems.add("missingRate")
            if o["cancelled"]:
                problems.clear()
            o["cancelled"] = bool(o["cancelled"])
            o["figures"] = figures
            o["base_rate"] = to_base
            # Money without a rate is never added to other money.
            o["base"] = figures.times(to_base) if to_base is not None else None
            o["rates"] = sorted(used)
            o["problems"] = sorted(problems)
        return orders

    # ---- backup -------------------------------------------------------------------------------------

    @property
    def backup_folder(self) -> Path:
        return self.path.parent / "backups"

    def backup(self) -> Path:
        self.backup_folder.mkdir(exist_ok=True)
        target = self.backup_folder / f"sellerpilot-{datetime.now():%Y%m%d-%H%M%S-%f}.db"
        with self.lock:
            copy = sqlite3.connect(target)
            try:
                self.db.backup(copy)
                # One file without a separate log, so it can be copied and sent.
                copy.execute("PRAGMA journal_mode = DELETE")
            finally:
                copy.close()
        for old in self.backups()[KEEP_BACKUPS:]:
            old.unlink(missing_ok=True)
        return target

    def backups(self) -> list[Path]:
        return sorted(self.backup_folder.glob("sellerpilot-*.db"), reverse=True)

    def restore(self, source: Path) -> None:
        """Replaces everything. The state before is kept as a backup."""
        try:
            other = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
        except sqlite3.Error:
            raise InputError("badBackup") from None
        try:
            check_ledger(other)
            with self.lock:
                self.backup()
                other.backup(self.db)
                self._computed = None
        finally:
            other.close()

    def clear(self) -> None:
        with self.lock:
            self.backup()
            with self.write() as db:
                for table in ("lines", "orders", "imports", "stock", "costs", "products", "ads", "rules", "rates", "shops"):
                    db.execute(f"DELETE FROM {table}")
                db.execute("DELETE FROM settings WHERE key = 'sample'")


def check_ledger(db: sqlite3.Connection) -> None:
    try:
        ours = db.execute("PRAGMA application_id").fetchone()[0] == APPLICATION
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if ours and version > FORMAT:
            raise InputError("newerFormat", version)
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        extra = db.execute("SELECT count(*) FROM sqlite_master WHERE type IN ('trigger', 'view')").fetchone()[0]
        needed = set(re.findall(r"CREATE TABLE (\w+)", SCHEMA))
        if not ours or extra or not needed <= tables or db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise InputError("badBackup")
    except sqlite3.DatabaseError:
        raise InputError("badBackup") from None


def to_rule(r: Any) -> Rule:
    return Rule(*(Decimal(r[k]) for k in ("percent", "fixed", "minimum", "tax_percent", "customs_percent")))


def rule_texts(rule: Rule) -> dict[str, str]:
    return {k: str(getattr(rule, k)) for k in ("percent", "fixed", "minimum", "tax_percent", "customs_percent")}


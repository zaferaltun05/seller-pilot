from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import sqlite3
from typing import Any

from .finance import D, FeeRule, compute_order_profit, money


def _now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    shop TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    price TEXT NOT NULL,
    unit_cost TEXT NOT NULL,
    shipping_cost TEXT NOT NULL,
    stock_qty INTEGER NOT NULL DEFAULT 0,
    low_stock_threshold INTEGER NOT NULL DEFAULT 5,
    updated_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fee_rules (
    id TEXT PRIMARY KEY,
    shop TEXT NOT NULL,
    name TEXT NOT NULL,
    percent_rate TEXT NOT NULL,
    fixed_fee TEXT NOT NULL,
    min_fee TEXT NOT NULL DEFAULT '0.00',
    tax_percent TEXT NOT NULL DEFAULT '0.00',
    note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    order_date TEXT NOT NULL,
    shop TEXT NOT NULL,
    sku TEXT NOT NULL,
    qty INTEGER NOT NULL,
    gross_amount TEXT NOT NULL,
    shipping_charged TEXT NOT NULL DEFAULT '0.00',
    shipping_cost TEXT NOT NULL DEFAULT '0.00',
    ad_cost TEXT NOT NULL DEFAULT '0.00',
    refund_amount TEXT NOT NULL DEFAULT '0.00',
    status TEXT NOT NULL DEFAULT 'completed',
    currency TEXT NOT NULL DEFAULT 'USD',
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS stock_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL,
    delta INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_utc TEXT NOT NULL
);
"""


class SellerStore:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)
            count = conn.execute("SELECT COUNT(*) FROM fee_rules").fetchone()[0]
            if count == 0:
                self._seed_sample_data(conn)

    def _seed_sample_data(self, conn: sqlite3.Connection) -> None:
        now = _now_utc()
        rules = [
            ("rule-etsy", "Etsy", "Etsy Standard (Editable)", "9.50", "0.45", "0.20", "0.00", "User-editable template (6.5% transaction + ~3% payment + $0.20 listing; verify your own shop rates)."),
            ("rule-shopify", "Shopify", "Shopify Basic (Editable)", "2.90", "0.30", "0.00", "0.00", "User-editable payment processing template; verify your own plan rates."),
            ("rule-direct", "Direct", "Direct / Wholesale", "0.00", "0.00", "0.00", "0.00", "Zero marketplace commission."),
        ]
        conn.executemany(
            "INSERT INTO fee_rules (id, shop, name, percent_rate, fixed_fee, min_fee, tax_percent, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rules,
        )

        products = [
            ("TEE-BLK-L", "Organic Cotton Tee (Sample)", "Etsy", "USD", "28.00", "9.50", "4.80", 24, 6, now),
            ("MUG-CER-11", "Matte Ceramic Mug 11oz (Sample)", "Etsy", "USD", "16.50", "5.20", "6.90", 4, 8, now),
            ("TOTE-CNV-01", "Heavyweight Canvas Tote (Sample)", "Shopify", "USD", "24.00", "6.40", "4.20", 38, 10, now),
            ("POST-A3-FRM", "Framed Botanical Print A3 (Sample)", "Shopify", "USD", "46.00", "14.00", "7.50", 3, 5, now),
        ]
        conn.executemany(
            "INSERT INTO products (sku, title, shop, currency, price, unit_cost, shipping_cost, stock_qty, low_stock_threshold, updated_utc) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            products,
        )

        orders = [
            ("ETSY-10421", "2026-12-18", "Etsy", "TEE-BLK-L", 2, "56.00", "6.00", "5.80", "3.50", "0.00", "completed", "USD", "Sample order"),
            ("ETSY-10422", "2026-12-19", "Etsy", "MUG-CER-11", 1, "13.20", "0.00", "6.90", "2.40", "0.00", "completed", "USD", "20% discount + free shipping (loss example)"),
            ("SHOP-8810", "2026-12-20", "Shopify", "TOTE-CNV-01", 3, "72.00", "5.00", "6.10", "4.00", "0.00", "completed", "USD", "Sample bundle"),
            ("SHOP-8811", "2026-12-21", "Shopify", "POST-A3-FRM", 1, "46.00", "8.00", "7.50", "2.00", "0.00", "shipped", "USD", "Sample framed print"),
        ]
        conn.executemany(
            "INSERT INTO orders (order_id, order_date, shop, sku, qty, gross_amount, shipping_charged, shipping_cost, ad_cost, refund_amount, status, currency, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            orders,
        )

    def list_fee_rules(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM fee_rules ORDER BY shop, name").fetchall()
            return [dict(r) for r in rows]

    def get_fee_rule_for_shop(self, shop: str) -> FeeRule:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM fee_rules WHERE lower(shop) = lower(?) LIMIT 1", (shop,)).fetchone()
            if row is None:
                return FeeRule("default", shop, "Default", Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"))
            return FeeRule(
                id=row["id"],
                shop=row["shop"],
                name=row["name"],
                percent_rate=D(row["percent_rate"]),
                fixed_fee=D(row["fixed_fee"]),
                min_fee=D(row["min_fee"]),
                tax_percent=D(row["tax_percent"]),
                note=row["note"],
            )

    def upsert_fee_rule(self, data: dict[str, Any]) -> dict[str, Any]:
        rid = str(data.get("id") or f"rule-{data.get('shop', 'custom').lower()}").strip()
        shop = str(data.get("shop") or "Custom").strip()
        name = str(data.get("name") or f"{shop} Rule").strip()
        percent_rate = f"{money(D(data.get('percent_rate', '0'))):.2f}"
        fixed_fee = f"{money(D(data.get('fixed_fee', '0'))):.2f}"
        min_fee = f"{money(D(data.get('min_fee', '0'))):.2f}"
        tax_percent = f"{money(D(data.get('tax_percent', '0'))):.2f}"
        note = str(data.get("note") or "")
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO fee_rules (id, shop, name, percent_rate, fixed_fee, min_fee, tax_percent, note)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                   shop=excluded.shop, name=excluded.name, percent_rate=excluded.percent_rate,
                   fixed_fee=excluded.fixed_fee, min_fee=excluded.min_fee,
                   tax_percent=excluded.tax_percent, note=excluded.note""",
                (rid, shop, name, percent_rate, fixed_fee, min_fee, tax_percent, note),
            )
            row = conn.execute("SELECT * FROM fee_rules WHERE id = ?", (rid,)).fetchone()
            return dict(row)

    def list_products(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM products ORDER BY sku").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["low_stock"] = int(d["stock_qty"]) <= int(d["low_stock_threshold"])
                out.append(d)
            return out

    def upsert_product(self, data: dict[str, Any]) -> dict[str, Any]:
        sku = str(data.get("sku") or "").strip().upper()
        if not sku:
            raise ValueError("SKU is required.")
        title = str(data.get("title") or sku).strip()
        shop = str(data.get("shop") or "Etsy").strip()
        currency = str(data.get("currency") or "USD").strip().upper()
        price = f"{money(D(data.get('price', '0'))):.2f}"
        unit_cost = f"{money(D(data.get('unit_cost', '0'))):.2f}"
        shipping_cost = f"{money(D(data.get('shipping_cost', '0'))):.2f}"
        stock_qty = int(data.get("stock_qty", 0))
        if stock_qty < 0:
            raise ValueError("Stock quantity cannot be negative.")
        low_thresh = max(0, int(data.get("low_stock_threshold", 5)))
        now = _now_utc()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO products (sku, title, shop, currency, price, unit_cost, shipping_cost, stock_qty, low_stock_threshold, updated_utc)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(sku) DO UPDATE SET
                   title=excluded.title, shop=excluded.shop, currency=excluded.currency,
                   price=excluded.price, unit_cost=excluded.unit_cost, shipping_cost=excluded.shipping_cost,
                   stock_qty=excluded.stock_qty, low_stock_threshold=excluded.low_stock_threshold, updated_utc=excluded.updated_utc""",
                (sku, title, shop, currency, price, unit_cost, shipping_cost, stock_qty, low_thresh, now),
            )
            row = conn.execute("SELECT * FROM products WHERE sku = ?", (sku,)).fetchone()
            res = dict(row)
            res["low_stock"] = res["stock_qty"] <= res["low_stock_threshold"]
            return res

    def adjust_stock(self, sku: str, delta: int, reason: str = "manual") -> dict[str, Any]:
        sku_clean = sku.strip().upper()
        with self._connect() as conn:
            row = conn.execute("SELECT stock_qty FROM products WHERE sku = ?", (sku_clean,)).fetchone()
            if row is None:
                raise ValueError(f"Product SKU '{sku_clean}' not found.")
            new_qty = int(row["stock_qty"]) + int(delta)
            if new_qty < 0:
                raise ValueError("Adjustment would result in negative stock.")
            now = _now_utc()
            conn.execute("UPDATE products SET stock_qty = ?, updated_utc = ? WHERE sku = ?", (new_qty, now, sku_clean))
            conn.execute(
                "INSERT INTO stock_movements (sku, delta, reason, created_utc) VALUES (?, ?, ?, ?)",
                (sku_clean, int(delta), reason.strip() or "manual", now),
            )
            updated = dict(conn.execute("SELECT * FROM products WHERE sku = ?", (sku_clean,)).fetchone())
            updated["low_stock"] = updated["stock_qty"] <= updated["low_stock_threshold"]
            return updated

    def delete_product(self, sku: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM products WHERE sku = ?", (sku.strip().upper(),))
            return cur.rowcount > 0

    def create_order(self, data: dict[str, Any], allow_duplicate: bool = False) -> tuple[bool, dict[str, Any] | str]:
        oid = str(data.get("order_id") or "").strip()
        if not oid:
            raise ValueError("order_id is required.")
        order_date = str(data.get("order_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")).strip()
        shop = str(data.get("shop") or "Etsy").strip()
        sku = str(data.get("sku") or "UNKNOWN").strip().upper()
        qty = max(1, int(data.get("qty", 1)))
        gross = f"{money(D(data.get('gross_amount', '0'))):.2f}"
        ship_chg = f"{money(D(data.get('shipping_charged', '0'))):.2f}"
        ship_cost = f"{money(D(data.get('shipping_cost', '0'))):.2f}"
        ad_cost = f"{money(D(data.get('ad_cost', '0'))):.2f}"
        refund = f"{money(D(data.get('refund_amount', '0'))):.2f}"
        status = str(data.get("status") or "completed").strip().lower()
        currency = str(data.get("currency") or "USD").strip().upper()
        notes = str(data.get("notes") or "")

        with self._connect() as conn:
            exists = conn.execute("SELECT 1 FROM orders WHERE order_id = ?", (oid,)).fetchone()
            if exists and not allow_duplicate:
                return False, f"Duplicate order_id '{oid}' skipped."
            conn.execute(
                """INSERT OR REPLACE INTO orders
                   (order_id, order_date, shop, sku, qty, gross_amount, shipping_charged, shipping_cost, ad_cost, refund_amount, status, currency, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (oid, order_date, shop, sku, qty, gross, ship_chg, ship_cost, ad_cost, refund, status, currency, notes),
            )
            return True, dict(conn.execute("SELECT * FROM orders WHERE order_id = ?", (oid,)).fetchone())

    def list_orders_with_profit(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            products = {r["sku"]: dict(r) for r in conn.execute("SELECT * FROM products").fetchall()}
            rows = conn.execute("SELECT * FROM orders ORDER BY order_date DESC, order_id DESC").fetchall()

        result: list[dict[str, Any]] = []
        for r in rows:
            o = dict(r)
            prod = products.get(o["sku"])
            unit_cost = D(prod["unit_cost"]) if prod else Decimal("0.00")
            ship_cost = D(o["shipping_cost"])
            if ship_cost == 0 and prod:
                ship_cost = D(prod["shipping_cost"])
            rule = self.get_fee_rule_for_shop(o["shop"])
            bd = compute_order_profit(
                order_id=o["order_id"],
                qty=int(o["qty"]),
                gross_amount=D(o["gross_amount"]),
                shipping_charged=D(o["shipping_charged"]),
                unit_cost=unit_cost,
                shipping_cost=ship_cost,
                ad_cost=D(o["ad_cost"]),
                refund_amount=D(o["refund_amount"]),
                rule=rule,
            )
            o["product_title"] = prod["title"] if prod else o["sku"]
            o["breakdown"] = bd.to_dict()
            result.append(o)
        return result

    def get_dashboard(self) -> dict[str, Any]:
        orders = self.list_orders_with_profit()
        products = self.list_products()
        rules = self.list_fee_rules()

        total_rev = Decimal("0.00")
        total_fees = Decimal("0.00")
        total_cogs = Decimal("0.00")
        total_profit = Decimal("0.00")
        loss_orders = 0

        for o in orders:
            b = o["breakdown"]
            total_rev += D(b["revenue"])
            total_fees += D(b["commission_fee"]) + D(b["tax_amount"])
            total_cogs += D(b["cogs"]) + D(b["shipping_cost"]) + D(b["ad_cost"]) + D(b["refund_amount"])
            total_profit += D(b["net_profit"])
            if b["is_loss"]:
                loss_orders += 1

        margin_pct = money((total_profit / total_rev) * Decimal("100")) if total_rev > 0 else Decimal("0.00")
        low_stock_count = sum(1 for p in products if p["low_stock"])

        return {
            "kpis": {
                "order_count": len(orders),
                "total_revenue": f"{money(total_rev):.2f}",
                "total_fees": f"{money(total_fees):.2f}",
                "total_costs": f"{money(total_cogs):.2f}",
                "net_profit": f"{money(total_profit):.2f}",
                "margin_pct": f"{margin_pct:.2f}",
                "loss_orders": loss_orders,
                "low_stock_count": low_stock_count,
            },
            "orders": orders,
            "products": products,
            "fee_rules": rules,
        }

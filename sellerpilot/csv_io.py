from __future__ import annotations

import csv
import io
from typing import Any

from .store import SellerStore

ETSY_TEMPLATE_CSV = (
    "Sale Date,Order ID,SKU,Item Name,Quantity,Item Total,Shipping,Order Status\n"
    "2026-12-22,ETSY-20001,TEE-BLK-L,Organic Cotton Tee (Sample),1,28.00,4.50,completed\n"
    "2026-12-22,ETSY-20002,MUG-CER-11,Matte Ceramic Mug 11oz (Sample),2,33.00,5.00,completed\n"
)

SHOPIFY_TEMPLATE_CSV = (
    "Name,Created at,Lineitem sku,Lineitem name,Lineitem quantity,Lineitem price,Shipping,Financial Status\n"
    "#1001,2026-12-22,TOTE-CNV-01,Heavyweight Canvas Tote (Sample),2,48.00,5.00,paid\n"
    "#1002,2026-12-22,POST-A3-FRM,Framed Botanical Print A3 (Sample),1,46.00,8.00,paid\n"
)


def decode_csv_bytes(raw: bytes) -> str:
    """Decode UTF-8-BOM, UTF-8, or Turkish Windows-1254 (cp1254) CSV safely."""
    for enc in ("utf-8-sig", "utf-8", "cp1254", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def import_orders_csv(store: SellerStore, csv_text: str) -> dict[str, Any]:
    """
    Auto-detect Etsy, Shopify, or generic SellerPilot CSV columns and import orders
    with duplicate order_id protection.
    """
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        raise ValueError("CSV file has no header row.")

    headers = {h.strip().lower(): h for h in reader.fieldnames if h}
    imported = 0
    duplicates = 0
    errors: list[str] = []

    is_etsy = "order id" in headers and "item total" in headers
    is_shopify = "name" in headers and "lineitem sku" in headers

    for idx, row in enumerate(reader, start=2):
        try:
            if is_etsy:
                order_data = {
                    "order_id": row[headers["order id"]],
                    "order_date": row.get(headers.get("sale date", ""), "")[:10] or "2026-12-22",
                    "shop": "Etsy",
                    "sku": row.get(headers.get("sku", ""), "ETSY-ITEM"),
                    "qty": int(row.get(headers.get("quantity", ""), "1") or "1"),
                    "gross_amount": row.get(headers["item total"], "0"),
                    "shipping_charged": row.get(headers.get("shipping", ""), "0"),
                    "status": row.get(headers.get("order status", ""), "completed"),
                    "notes": "Imported from Etsy CSV",
                }
            elif is_shopify:
                order_data = {
                    "order_id": row[headers["name"]],
                    "order_date": row.get(headers.get("created at", ""), "")[:10] or "2026-12-22",
                    "shop": "Shopify",
                    "sku": row.get(headers["lineitem sku"], "SHOP-ITEM"),
                    "qty": int(row.get(headers.get("lineitem quantity", ""), "1") or "1"),
                    "gross_amount": row.get(headers.get("lineitem price", ""), "0"),
                    "shipping_charged": row.get(headers.get("shipping", ""), "0"),
                    "status": row.get(headers.get("financial status", ""), "paid"),
                    "notes": "Imported from Shopify CSV",
                }
            else:
                oid_col = headers.get("order_id") or headers.get("order id") or headers.get("id")
                if not oid_col:
                    raise ValueError("Missing order_id column.")
                order_data = {
                    "order_id": row[oid_col],
                    "order_date": row.get(headers.get("order_date", headers.get("date", "")), "2026-12-22"),
                    "shop": row.get(headers.get("shop", ""), "Direct"),
                    "sku": row.get(headers.get("sku", ""), "GENERIC"),
                    "qty": int(row.get(headers.get("qty", headers.get("quantity", "")), "1") or "1"),
                    "gross_amount": row.get(headers.get("gross_amount", headers.get("amount", "")), "0"),
                    "shipping_charged": row.get(headers.get("shipping_charged", ""), "0"),
                    "shipping_cost": row.get(headers.get("shipping_cost", ""), "0"),
                    "ad_cost": row.get(headers.get("ad_cost", ""), "0"),
                    "refund_amount": row.get(headers.get("refund_amount", ""), "0"),
                    "status": row.get(headers.get("status", ""), "completed"),
                }

            ok, _ = store.create_order(order_data, allow_duplicate=False)
            if ok:
                imported += 1
            else:
                duplicates += 1
        except Exception as exc:
            errors.append(f"Row {idx}: {exc}")

    return {
        "detected_format": "etsy" if is_etsy else "shopify" if is_shopify else "generic",
        "imported": imported,
        "duplicates": duplicates,
        "errors": errors,
    }


def export_orders_csv(store: SellerStore) -> str:
    orders = store.list_orders_with_profit()
    buf = io.StringIO()
    cols = [
        "order_id", "order_date", "shop", "sku", "qty", "revenue",
        "cogs", "shipping_cost", "commission_fee", "tax_amount",
        "ad_cost", "refund_amount", "net_profit", "margin_pct", "status",
    ]
    writer = csv.DictWriter(buf, fieldnames=cols)
    writer.writeheader()
    for o in orders:
        b = o["breakdown"]
        writer.writerow({
            "order_id": o["order_id"],
            "order_date": o["order_date"],
            "shop": o["shop"],
            "sku": o["sku"],
            "qty": o["qty"],
            "revenue": b["revenue"],
            "cogs": b["cogs"],
            "shipping_cost": b["shipping_cost"],
            "commission_fee": b["commission_fee"],
            "tax_amount": b["tax_amount"],
            "ad_cost": b["ad_cost"],
            "refund_amount": b["refund_amount"],
            "net_profit": b["net_profit"],
            "margin_pct": b["margin_pct"],
            "status": o["status"],
        })
    return buf.getvalue()

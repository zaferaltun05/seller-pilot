# SellerPilot — System Architecture

- `sellerpilot/finance.py`: Pure `decimal.Decimal` financial calculations (order net profit, margin %, break-even price, target-margin price, discount/free-shipping simulator, desi volumetric weight).
- `sellerpilot/store.py`: SQLite WAL persistence (`products`, `orders`, `fee_rules`, `stock_movements`) with parameterized queries and negative-stock guards.
- `sellerpilot/csv_io.py`: Multi-encoding (`utf-8-sig`, `utf-8`, `cp1254`) CSV importer with Etsy/Shopify/generic auto-detection, duplicate order protection, and CSV templates/exports.
- `sellerpilot/server.py`: Hardened `127.0.0.1` `ThreadingHTTPServer` enforcing `Host`, `Origin`, and `Content-Type`.
- `sellerpilot/web/`: Ledger UI (Georgia headings, tabular figures, green profit, red double-underline loss, EN/TR, Light/Dark).

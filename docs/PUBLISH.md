# SellerPilot — Publish & Portfolio Metadata

- **Repository Name:** `sellerpilot`
- **Short Description (EN):** Zero-dependency offline e-commerce seller profit ledger (Python, SQLite WAL, exact Decimal arithmetic) with Etsy/Shopify CSV templates, stock tracking, and discount simulator.
- **Short Description (TR):** Etsy/Shopify CSV şablonları, stok takibi, indirim simülatörü ve kesin Decimal kâr hesabına sahip bağımlılıksız çevrimdışı e-ticaret satıcı paneli.
- **GitHub Topics:** `ecommerce`, `profit-calculator`, `etsy`, `shopify`, `sqlite`, `python`, `decimal`, `csv`, `local-first`, `open-source`
- **Technologies:** Python 3.11+, SQLite (WAL), Decimal, HTML/CSS/JS, pytest, GitHub Actions

## Highlights
- Exact `Decimal` financial engine (zero float rounding bugs) with per-order transparent breakdowns, break-even pricing, target-margin suggestions, and discount simulation.
- Auto-detecting Etsy, Shopify, and Turkish Windows-1254 CSV importer with duplicate order protection.
- Zero runtime dependencies — portable zip passes unpacked empty-folder smoke test.

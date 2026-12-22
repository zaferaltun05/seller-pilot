# SellerPilot

<p align="center">
  <img src="assets/logo.svg" alt="SellerPilot Logo" width="120" height="120" />
</p>

**SellerPilot** is a 100% offline, zero-dependency e-commerce seller profit ledger powered by Python (**SQLite WAL** + exact **Decimal** money arithmetic) and a clean **Ledger** web UI. Track products and low-stock alerts, calculate real net profit after fees, shipping, ads, refunds, and tax, simulate discount campaigns, and import/export **Etsy** and **Shopify** CSV files—with **zero live shop login and zero fake API integration claims**.

- **Turkish documentation:** [README.tr.md](README.tr.md)
- **User Guide:** [docs/USER_GUIDE.md](docs/USER_GUIDE.md)
- **Architecture:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Security Policy:** [SECURITY.md](SECURITY.md)

## Features

- **Exact Decimal Profit Ledger:** Zero floating-point rounding errors (`decimal.Decimal` with `ROUND_HALF_UP`). Click any order to inspect the full calculation breakdown; losing orders are clearly flagged with red double-underlines.
- **Product Catalog & Stock Movements:** SQLite-backed SKU catalog with unit cost, shipping cost, stock quantity, quick `+5` / `-1` stock adjustments, negative-stock refusal, and low-stock warnings.
- **Etsy & Shopify CSV Import/Export:** Auto-detects Etsy, Shopify, and generic CSV headers (supporting UTF-8, UTF-8-BOM, and Turkish `Windows-1254`), prevents duplicate `order_id` imports, and exports ready-to-use Etsy/Shopify CSV templates and profit ledger CSVs.
- **Discount, Break-Even & Desi Simulator:** Test percentage discounts and free-shipping campaigns against editable shop fee rules, compute exact break-even price and 25% margin target price, and calculate volumetric weight (desi).
- **Zero-Dependency Local Security (`127.0.0.1`):** Pure Python 3.11+ standard library; enforces `Host`, `Origin`, and `Content-Type: application/json` (`403`/`415`/`400`/`413`).
- **Bilingual & Dual Theme:** Complete **English** and **Turkish** UI (100% key parity test) and **Light** / **Dark** ledger themes.

## Honesty Disclosure (No Live Shop API)

> SellerPilot is strictly an **offline, file-based** ledger. It does **not** connect to live Etsy or Shopify APIs, does not request OAuth tokens or shop passwords, and ships user-editable fee templates rather than claiming official real-time marketplace rates.

## Screenshots

| Profit Ledger (Light · EN) | Profit Ledger (Dark · TR) |
|---|---|
| ![SellerPilot Light EN](docs/screenshots/ledger-light-en.png) | ![SellerPilot Dark TR](docs/screenshots/ledger-dark-tr.png) |

## Quick Start

Requires Python 3.11+ (zero `pip install` needed at runtime!).

```bash
python -m sellerpilot.server
```
Open `http://127.0.0.1:47880` in your browser.

### Run Tests, Package & Smoke Check
```bash
python -m pytest -v
python scripts/package.py
python scripts/smoke_package.py
```

## License

MIT — see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

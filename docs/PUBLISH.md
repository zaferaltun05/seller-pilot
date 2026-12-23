# Publishing notes

Nothing has been published. There is no remote.

- **Repository name:** `sellerpilot`
- **Description (EN):** Local profit ledger for small online shops: orders from CSV or Excel, dated costs and fees, stock, break-even prices, PDF and Excel reports. No shop login.
- **Description (TR):** Küçük çevrimiçi mağazalar için yerel kâr defteri: CSV ve Excel'den sipariş, tarihli maliyet ve komisyon, stok, başabaş fiyatı, PDF ve Excel raporu. Mağaza girişi yok.
- **Topics:** `ecommerce`, `bookkeeping`, `profit-calculator`, `etsy`, `shopify`, `sqlite`, `python`, `csv`, `xlsx`, `local-first`

## Before the first release

1. Import one real export of Etsy and one of Shopify, and correct `NAMES` in `importer.py` if needed.
2. Let the CI run on GitHub once.
3. `python scripts/package.py`, `python scripts/smoke_package.py`, then upload the ZIP and `SHA256SUMS.txt` from `releases/`.
4. Turn on private vulnerability reporting, which `SECURITY.md` refers to.

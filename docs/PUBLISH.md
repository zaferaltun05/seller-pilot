# Publishing notes

- **Repository:** [seller-pilot](https://github.com/zaferaltun05/seller-pilot)
- **Description (EN):** Local profit ledger for small online shops: orders from CSV or Excel, dated costs and fees, stock, break-even prices, PDF and Excel reports. No shop login.
- **Description (TR):** Küçük çevrimiçi mağazalar için yerel kâr defteri: CSV ve Excel'den sipariş, tarihli maliyet ve komisyon, stok, başabaş fiyatı, PDF ve Excel raporu. Mağaza girişi yok.
- **Topics:** `ecommerce`, `bookkeeping`, `profit-calculator`, `etsy`, `shopify`, `sqlite`, `python`, `csv`, `xlsx`, `local-first`

## Making a release

1. `python -m pytest`, `python scripts/package.py`, `python scripts/smoke_package.py`
2. Push to `main` and wait until the GitHub Actions run is green.
3. Create the tag and the release, and attach the ZIP and `SHA256SUMS.txt` from `releases/v<version>/`.

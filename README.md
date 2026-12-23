<p align="center"><img src="sellerpilot/web/logo.svg" alt="SellerPilot logo" width="110" height="110" /></p>

# SellerPilot

A profit ledger for small online shops that runs on your own computer. Bring your orders as a CSV or Excel file or type
them in, enter your costs, and see what is really left after fees, shipping, advertising, refunds and tax.

[Türkçe](README.tr.md) · [User guide](docs/USER_GUIDE.md) · [Architecture](docs/ARCHITECTURE.md) · [Limits](docs/KNOWN_LIMITATIONS.md)

![Overview with revenue and net profit per month](docs/screenshots/overview-light-en.png)

**SellerPilot does not connect to Etsy, Shopify or any other shop.** There is no login and no API. It also knows no official
fee, tax or exchange rates: every rate is your own entry, with a date and a note about its source.

## What it does

- **Import** of CSV and Excel files: Etsy order items, Shopify orders, or any table after assigning its columns. You see the
  result before anything is saved. Orders that are already there are skipped, and a whole import can be undone.
- **Orders by hand** with several lines, discount, refund, returned pieces and cancellation.
- **Net profit for every order, with the calculation.** Costs, fees and exchange rates are valid from a date, so a new price
  does not change old orders.
- **Several shops and currencies.** Money in different currencies is never added without a rate you entered. Orders without
  a rate, a cost or a fee are named instead of silently counted wrong.
- **Calculator** for break-even price, price for a wanted margin, discounts, free shipping and volumetric weight (desi).
- **Stock** that follows sales, returns and cancellations, with a warning when it runs low.
- **Charts and reports** by period, product and shop: PDF, Excel with real numbers, and CSV.
- **Backup** once a day, restore with one click.
- English and Turkish, light and dark.

| One order explained | Calculator |
|---|---|
| ![Order with every step of the calculation](docs/screenshots/order-light-en.png) | ![Break-even price and discount](docs/screenshots/calculator-dark-en.png) |
| **Import with preview** | **Turkish, dark** |
| ![Import preview](docs/screenshots/import-light-en.png) | ![Overview in Turkish](docs/screenshots/overview-dark-tr.png) |

The pictures show the invented example data that comes with the program.

## Start

**Download:** the portable ZIP and its `SHA256SUMS.txt` are on the [releases page](https://github.com/zaferaltun05/seller-pilot/releases/latest).

You need [Python 3.11 or newer](https://www.python.org/downloads/) and nothing else.

- **Windows:** unpack the ZIP and open `start-sellerpilot.cmd`.
- **Linux and macOS:** `sh start-sellerpilot.sh`
- **From the source code:** `python -m sellerpilot`

The page opens in your browser at `http://127.0.0.1:47880/`. The ledger is the file `data/sellerpilot.db` next to the program.

| Variable | Meaning |
|---|---|
| `SELLERPILOT_DB` | another place for the ledger file |
| `SELLERPILOT_PORT` | another port; if it is taken, the next free one is used |
| `SELLERPILOT_NO_BROWSER=1` | do not open the browser |

## Development

```bash
pip install pytest
python -m pytest
python scripts/package.py          # ZIP and checksum in releases/
python scripts/smoke_package.py    # starts the ZIP from an empty folder
npm install --no-save playwright-core && node scripts/ui-check.mjs   # uses the interface in Google Chrome
```

## How it was made

SellerPilot was developed with AI coding agents (Claude Code and Antigravity) under human direction. The review notes are in [docs/REVIEW.md](docs/REVIEW.md).

## License

[MIT](LICENSE). SellerPilot is not connected with Etsy or Shopify; the names belong to their owners.

# Architecture

Python 3.11+ with the standard library only, one SQLite file, and a page in plain JavaScript.

```text
browser page (web/)  ──HTTP on 127.0.0.1──  server.py
                                              ├─ importer.py ── tables.py   CSV and Excel → orders
                                              ├─ store.py ───── finance.py  ledger and calculation
                                              └─ reports.py ─── pdf.py, tables.py   totals → PDF, Excel, CSV
```

| File | Task |
|---|---|
| `finance.py` | Rules for money: reading amounts, fees, profit, break-even, sharing amounts. `Decimal` only, no other module needed |
| `store.py` | SQLite ledger, checks on every entry, calculation of all orders, backup |
| `tables.py` | Reading and writing CSV and `.xlsx` |
| `importer.py` | From table rows to orders; guesses columns, decimal sign and date order and says when it is not sure |
| `reports.py` | Totals by period, product and shop, and the three report files |
| `pdf.py` | Small PDF writer with Helvetica and the Turkish letters |
| `server.py` | Local HTTP server, start and first backup |
| `sample.py` | Invented example data |
| `web/` | `app.js` (pages), `ui.js` (helpers, forms), `chart.js`, `locales/` |

## Ideas that matter

**Profit is never stored.** The ledger holds what the user entered: orders, and costs, fees, advertising and rates with their
dates. `Store.orders()` calculates all figures from them and keeps the result until the next change, also when another program
window changed the file (`PRAGMA data_version`). So no figure can be older than its entries.

**Parts always add up.** Each part of an order is rounded to cents and the profit is the sum of the parts. For the main currency
the parts are converted, not the profit. Products of one order share its amounts with `split`, whose parts give exactly the
total. Tables by period, product and shop therefore have the same sum.

**A preview is a real import.** `add_import(trial=True)` runs the same code in a transaction and rolls it back.

**Writes are all or nothing.** Each action is one SQLite transaction. An import uses a savepoint per order, so one bad order
does not stop the others.

**Errors are keys.** `InputError("badDate", "31.02.2026")` is translated by the page.

**Files are untrusted.** See [SECURITY.md](../SECURITY.md). The page sets text only as text; a test forbids `innerHTML`.

## Ledger format

`application_id` is `SPLT`, `user_version` is 1. The program refuses files of other programs and of newer versions and leaves
them unchanged. Amounts and rates are stored as text, so they stay exact.

## Speed

Measured with 50,000 orders on the development computer (Windows 11, Python 3.14): import 4 s for CSV and 6 s for Excel,
calculation 2.2 s after a change, overview 0.3 s.

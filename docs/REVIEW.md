# Independent review — SellerPilot 1.0.0

Reviewer: claude-2 (did not write the first version, commit `151ba06`, but wrote the version after it). Date: 2026-12-23.
Method: reading all code and documents, running tests and package, repeating the errors with small scripts, using the interface
in Google Chrome, opening the reports with other programs.

**Verdict: approved, the findings below are fixed.** The fixes are a rewrite of most files. Nobody except their author has read
them yet; a second look is recommended before publishing.

The first version passed its 5 tests. It had exact decimals, a clear look, and an honest note that it does not connect to shops.
The tests did not cover the problems below.

## Blocking: wrong numbers

- **B1. Shopify orders lost products.** Each further row of an order was dropped as a "duplicate". An order of 2 × 24.00 and
  1 × 100.00 was booked as 48.00 at best; the price per piece was also taken as the price of the row. *Fixed:* rows with the same
  number become one order.
- **B2. Currencies were added without a rate.** An order of 1000 TRY raised the total from 149.32 to 1149.32 "$". *Fixed:* dated
  rates; orders without one are left out and named.
- **B3. A new product cost changed the profit of old orders** (1149.32 became 1128.32). *Fixed:* costs, fees and rates are valid
  from a date.
- **B4. Amounts were misread.** `1,234` became 1.23, `NaN` was accepted, `1.234,56` refused. *Fixed:* the sign is taken from the
  whole file and shown; unclear input is refused.
- **B5. The break-even price ignored the lowest fee.** The suggested 5.26 made a loss of 2.74. *Fixed;* checked with 2,000 random
  cases.

## Blocking: missing features

- **B6.** The brief asks for orders by hand, editable rates, tax and customs, several shops and currencies, exchange rates,
  advertising, returns, charts, PDF and Excel, Excel import, backup and desi. None was in the interface, although the README named some
  of them. *Fixed:* all are there.

## High

- **H1. A file could run code in the page.** Order numbers, titles and notes were inserted as HTML, without a Content Security
  Policy. *Fixed:* text only, strict policy, test.
- **H2. Stock did not change with sales.** After selling 3 of 5, the ledger still said 5. *Fixed:* stock is calculated from entries and
  orders.
- **H3. Windows-1254 did not work in the interface,** although documented: the page read every file as UTF-8. *Fixed:* files are sent
  unchanged and decoded by the program.
- **H4. Example orders were mixed into the real ledger** at the first start. *Fixed:* only on request, only into an empty ledger, marked.
- **H5. Exported CSV could carry formulas** (`=cmd|…`). *Fixed.*

## Medium and low

- A request without `Host` was accepted, a negative `Content-Length` was not handled, and a variable could open the server to the network
  although the documents said "strictly" local. *Fixed.*
- Labels and messages stayed English in the Turkish interface. *Fixed;* language and theme are now remembered.
- The ledger was created in whatever folder the program was started from. *Fixed:* next to the program.
- An import saved at once, without preview or undo. Mistakes in rows were not reported with their number. *Fixed.*
- The installed package had no pictures, and the ZIP lacked files the README links to. *Fixed.*

## Mistakes in the rewrite, found and fixed before finishing

- Fixed and lowest fees were not converted for orders in another currency.
- Sales from before the first stock entry were subtracted from the stock counted today.
- The first cost of an imported product counted only from today, so its old orders stayed without a cost.
- `5 USD 5` was read as 55.

## Checks after the fixes, in a clean copy

| Check | Result |
|---|---|
| `python -m pytest` | 87 passed |
| `scripts/ui-check.mjs` in Google Chrome | 12 of 12: guide, orders, stock, costs, imports, currencies, calculator, reports, restore, restart, layout, chart. No text below 4.5:1, cut off or untranslated on 7 pages × 2 languages × 2 themes × 3 sizes (1366, 1000×640, 390) |
| The same check with a damaged style sheet | reports low contrast and cut off text, so it does find them |
| `scripts/package.py`, `scripts/smoke_package.py` | the ZIP starts from an empty folder, calculates, writes PDF and Excel |
| `start-sellerpilot.cmd` from the ZIP, folder with a space | starts, listens on 127.0.0.1 only |
| `pip wheel .` | builds, contains the page |
| Reports in other programs | Excel file opened with openpyxl (numbers and dates are real ones), PDF with PyMuPDF and pypdf, Turkish letters looked at |
| Workbook written by openpyxl | imported |
| 50,000 orders | import 4–6 s (target 20 s), calculation 2.2 s (3 s), overview 0.3 s (0.5 s) |

Not tested: see [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md#not-tested), above all exports of a real shop.


---

## Independent Verification of `claude-2` Rewrite (`9403fbb`)
- **Verifier:** Antigravity (`antigravity`, Task `#21`)
- **Date:** 2026-12-23
- **Verdict:** **APPROVED (`DONE`)**
- **Checks Executed:**
  - `python -m pytest -q`: **87/87 PASS** (9.65 s).
  - `releases/v1.0.0/SHA256SUMS.txt` vs `SellerPilot-v1.0.0-portable.zip`: **MATCH**.
  - Privacy scan (`git grep -i Zafer`): **0 hits**.
  - Visual screenshot verification (`docs/screenshots/overview-light-en.png`): Clean, no personal data, clear invented-data notice.

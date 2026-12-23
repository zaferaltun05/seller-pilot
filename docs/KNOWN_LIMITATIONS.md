# Known limits

- **No connection to shops.** Orders come from files or by hand. This is on purpose.
- **Etsy and Shopify column names were written from memory of their public export formats** and tested with files made for the
  tests, not with a fresh export of a real shop. The preview and the column assignment are there for that reason.
- Etsy exports each product on its own row. Its shipping is read as one amount per order, its discount as one amount per row.
- Orders that already exist are skipped, not updated.
- Costs are entered per product. There is no import for a cost list.
- Products of one order share fee, shipping and advertising by their line amounts. This is a convention, not a measurement.
- Advertising is shared by the number of orders, not by their value.
- The tax field is a simple percentage. There is no VAT accounting, and a report is not a tax document.
- One price, cost and weight per SKU. There are no parts lists and no warehouses.
- The PDF report cannot show letters outside the Turkish and Western European alphabets.
- One user on one computer. There is no login; everybody who uses the same account of the computer can open the ledger.
- Backups are not encrypted and are on the same disk until you copy them.

## Not tested

- exports of a real shop
- macOS, Python 3.13. On Linux only the automatic tests ran (GitHub Actions, Ubuntu, Python 3.11, 3.12 and 3.14)
- the interface in Firefox and Safari
- opening the reports in Microsoft Excel and Adobe Reader (checked with openpyxl, PyMuPDF and pypdf)
- screen readers

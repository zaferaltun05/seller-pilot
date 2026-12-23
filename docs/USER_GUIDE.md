# User guide

## First steps

1. **Shops & rates → Add shop.** Enter a name and the currency of the shop.
2. **Shops & rates → Add fees.** Enter what the shop takes: percent, fixed amount per order, lowest fee, and if you need them
   tax and customs. Write in the note where you read the rate. SellerPilot does not know or check official rates.
3. **Import** a file, or **Products → Add product** and **Orders → Add order**.
4. **Products → Costs.** Enter what a piece and its parcel cost you.

To look around first, load the example data on the overview page. "Clear everything" removes it.

## Import

Choose the shop and a `.csv` or `.xlsx` file. The preview shows the first orders exactly as they will be saved, how many are new
and which rows have a problem. Nothing is saved before you choose **Add to ledger**.

- **Columns.** Etsy order items and Shopify orders are recognised by their column names, other tables by common English and
  Turkish names. Open **Assign columns** to correct it. Needed are order number, date, product (SKU or name) and a price.
- **Price per piece or line amount.** If both are assigned, the price per piece times the quantity is used.
- **Amounts and dates.** `1.234,50` and `1,234.50` are both understood. If the file does not prove how amounts or dates are
  written (`03/04/2026`), a red note asks you to check, and you can change it.
- **Several rows with the same number** become one order. Shipping and refund are taken from the first row that has them.
  Discounts of the rows are added.
- **A row with a mistake** leaves out its whole order. The list names the row and the reason.
- **The same file again** adds nothing, because known order numbers of the shop are skipped. A changed order is therefore not
  updated; edit it by hand.
- **Undo import** removes the orders of a file, and the products it created if you have not used them.

New products from a file have no cost yet. The overview says so until you enter one.

## How profit is calculated

| Line | Calculation |
|---|---|
| Revenue | products − discount + shipping paid by the buyer |
| Refunds | money you gave back |
| Product cost | cost on the day of the order × pieces that did not come back into stock |
| Shipping cost | the highest shipping cost of the products, or the amount you entered for the order |
| Shop fees | revenue × percent + fixed fee, at least the lowest fee, minus fees the shop returned to you |
| Tax | (revenue − refunds) × percent |
| Customs | product cost × percent |
| Advertising | the amount for the order + its share of the advertising of the period |
| **Net profit** | revenue − refunds − all costs |

Click an order number to see these lines with their numbers. Everything is rounded to cents, and the totals are the sums of the
rounded lines.

**Entries with a date.** Costs, fees and exchange rates count from their date until the next entry. To change a price, add an
entry with a new date; editing an old entry changes the old orders. Without a date an entry counts from the beginning.

**Refunds and losses.** Enter the money you returned, the fees you got back and how many pieces are back in stock. A broken or
lost piece is not back in stock, so its cost stays in the order as a loss.

**Advertising of a period** is shared equally by the orders of the shop in that period. If there were no orders, it is not part
of any profit.

**Currencies.** Totals are shown in the main currency (Reports & backup → Settings). For other currencies add an exchange rate;
the newest rate on or before the day of the order is used, in either direction. Orders without a rate are left out of the totals
and counted in a note.

## Stock

Your first stock entry says how many pieces there are on that day. Sales from that day on are subtracted, cancelled orders and
returned pieces come back. By hand you cannot go below zero. A sale that really happened is always recorded, even if the stock
becomes negative; the product is then marked.

Products from an import do not track stock until you switch it on.

## Calculator

Choose the fees of a shop or enter your own numbers, then price, discount and costs of one piece. You see the profit before and
with the campaign, the **break-even price**, and the price for the margin you want. If fee, tax and margin together reach 100 %,
no price can do it, and the page says so. Nothing is saved.

**Volumetric weight** is length × width × height ÷ divisor: 40 × 30 × 20 cm is 8.00 with 3000 and 4.80 with 5000. Ask your
carrier for the divisor.

## Reports and backup

Choose shop and period, then **PDF** (totals), **Excel** (totals and every order) or **CSV** (orders). Each report names the
exchange rates it used and how many orders were left out. A report is not a tax document.

A backup is made at the first start of each day; the newest ten are kept in `data/backups`. They are on the same disk as the
ledger, so copy one somewhere else from time to time. **Restore** replaces the whole ledger and first keeps the present state as
a backup.

## Problems

- **The page does not answer:** the program window must stay open.
- **"Protected with a password":** save the Excel file without a password. Old `.xls` files must be saved as `.xlsx` or CSV.
- **The ledger cannot be opened:** the program changes nothing and names the file. Move it away and restore a backup.

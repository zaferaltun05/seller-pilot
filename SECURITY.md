# Security

SellerPilot keeps business data on one computer. It makes no connection to the internet, has no account and sends no statistics.

## Protection

- The server listens on `127.0.0.1` only. This cannot be changed.
- Requests need the right `Host`; a foreign `Origin` or `Sec-Fetch-Site` is refused. Data is accepted only as
  `application/json` or `application/octet-stream`, which other websites cannot send without permission. Nobody gets it.
- The page may load only its own files (Content Security Policy without exceptions). Text from files is shown as text only.
- Sizes are limited: 2 MB for entries, 40 MB for import files, 200,000 rows, 300 MB for each unpacked part of an Excel file.
  Excel files with a document type declaration are refused.
- Text that a spreadsheet would run as a formula gets an apostrophe in CSV reports. In Excel reports it is stored as text.
- A restored file must be an undamaged SellerPilot ledger without triggers or views. The state before is kept.
- The program writes no log of addresses or contents.

## Not protected

There is no login and no encryption. Other programs and people that use the same account of the computer can read the ledger.

## Report a problem

Please use "Report a vulnerability" in the Security tab of the repository, not a public issue. Do not attach a real ledger.

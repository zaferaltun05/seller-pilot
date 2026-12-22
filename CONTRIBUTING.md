# Contributing to SellerPilot

1. Always use `decimal.Decimal` for money and rates—never `float`.
2. Never add live marketplace API calls, telemetry, or third-party runtime dependencies.
3. Keep `sellerpilot/web/locales/en.json` and `tr.json` in 100% key parity.
4. Run `python -m pytest -v && python scripts/package.py && python scripts/smoke_package.py` before opening a pull request.

# Contributing

1. Money and rates are `Decimal`, never `float`.
2. No connection to shops, no telemetry, no packages at runtime.
3. No built-in fee, tax or exchange rates.
4. Every text of the interface is in both `web/locales/en.json` and `web/locales/tr.json`; a test compares them.
5. Text from files or users is set with `textContent` or the helper `h()`, never as HTML.
6. A change to the calculation needs a test with numbers worked out by hand.

Before a pull request run the commands from *Development* in the [README](README.md). Use invented data in tests and pictures.

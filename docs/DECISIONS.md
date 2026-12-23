# Decisions

1. **Python and a local page instead of .NET.** The project plan suggested C#. Python has exact decimals, SQLite, CSV, ZIP and an
   HTTP server built in, so the program needs no package and runs on Windows and Linux from the same ZIP. The price: Python has
   to be installed.
2. **Own readers and writers for Excel and PDF.** The needed part of both formats is small. In exchange there is no dependency,
   but also no formatting beyond what a report needs. The PDF uses the built-in Helvetica, so letters outside the Turkish and
   Western European alphabets appear as `?`; Excel and CSV reports hold them.
3. **Entries with a date instead of one current value.** Otherwise a new cost would rewrite the profit of past years.
4. **No rate without the user.** Programs with built-in "official" rates are wrong as soon as a shop changes them. SellerPilot has
   none, says so, and keeps a note about the source.
5. **Money without a rate is left out and named.** Adding it, or taking 1:1, would give a total that looks right and is not.
6. **Guess, show, ask.** The importer guesses columns, decimal sign and date order, because most files are clear. If a file
   proves nothing, the preview says so.
7. **Loopback only.** There is no login, so no other device may reach the server. There is no option to change that.

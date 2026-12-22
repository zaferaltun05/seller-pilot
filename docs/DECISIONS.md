# SellerPilot — Architectural Decisions

## ADR-001: Zero-Dependency Python 3.11+ (SQLite + Decimal) Over .NET WinForms
- **Context:** `PROJECT_TRACKER.md` suggested C# / .NET 10, SQLite while allowing the owner to choose a better-fitting runtime documented here.
- **Decision:** Build SellerPilot on Python 3.11+ standard library (`sqlite3`, `decimal`, `csv`, `http.server`) with a Ledger web UI.
- **Rationale:** Zero third-party runtime dependencies, exact `Decimal` money arithmetic built in, cross-platform Windows + Linux CI (`ubuntu-latest` + `windows-latest`), and a ~16 KB portable package that unpacks and runs immediately in any empty directory.

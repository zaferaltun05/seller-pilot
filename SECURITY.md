# Security Policy

- **100% Offline & Loopback Only:** Binds strictly to `127.0.0.1`. No shop login, no OAuth tokens, no outbound requests.
- **Host/Origin/Content-Type Guards:** Rejects foreign `Host`/`Origin` (`403`), non-JSON `POST` (`415`), malformed JSON (`400`), and oversized bodies > 10 MB (`413`).
- **Parameterized SQLite Queries:** Every SQL query uses bound parameters (`?`) to prevent SQL injection.
- **Static Path Containment:** File serving checks trailing path separator against `sellerpilot/web/`.

"""The local web server. It listens on this computer only and answers only its own page."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from functools import cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys
import tempfile
import threading
from typing import Any, Callable
from urllib.parse import parse_qsl, unquote, urlsplit
import webbrowser

from . import __version__, importer, reports, sample
from .finance import InputError, Rule, desi, money, number, simulate
from .store import Store, currency, day
from .tables import read_table, write_csv

HOST = "127.0.0.1"
PORT = 47880
WEB = Path(__file__).resolve().parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml"}
FILES = {f"/{p.relative_to(WEB).as_posix()}": p for p in WEB.rglob("*") if p.suffix in TYPES}
JSON_LIMIT = 2 * 1024 * 1024
FILE_LIMIT = 40 * 1024 * 1024
RESTORE_LIMIT = 500 * 1024 * 1024
PAGE = 50
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
Data = dict[str, Any]


class Refused(Exception):
    def __init__(self, status: int, key: str):
        self.status, self.key = status, key


@cache
def texts(code: str) -> dict[str, str]:
    code = code if code in ("en", "tr") else "en"
    return json.loads((WEB / "locales" / f"{code}.json").read_text(encoding="utf-8")) | {"code": code}


def plain(value: object) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(type(value))


def identity(data: Data) -> int:
    value = data.get("id")
    if type(value) is not int:
        raise InputError("notFound", value)
    return value


# ---- reading ----------------------------------------------------------------------------------------


def chosen(store: Store, query: Data) -> list[Data]:
    return reports.select(store, shop=query.get("shop", ""), first=day(query["from"]) if query.get("from") else "", last=day(query["to"]) if query.get("to") else "", search=query.get("q", ""), problem=query.get("problem", ""))


def state(store: Store, query: Data) -> Data:
    return {
        "version": __version__, "settings": store.settings(), "empty": store.is_empty(), "products": store.products(), "imports": store.imports(),
        "shops": store.rows("SELECT name, currency, (SELECT count(*) FROM orders WHERE shop = name) AS orders FROM shops ORDER BY name"),
        "rules": store.rows("SELECT * FROM rules ORDER BY shop, valid_from DESC"), "ads": store.rows("SELECT * FROM ads ORDER BY first DESC, id DESC"), "rates": store.rows("SELECT * FROM rates ORDER BY date DESC, id DESC"),
        "backups": [{"name": p.name, "size": p.stat().st_size} for p in store.backups()],
    }


def orders(store: Store, query: Data) -> Data:
    found = chosen(store, query)
    try:
        page = max(0, min(int(query.get("page", 0)), (len(found) - 1) // PAGE))
    except ValueError:
        raise InputError("badNumber", query["page"]) from None
    return {"count": len(found), "page": page, "pages": -(-len(found) // PAGE), "orders": [o | {"figures": o["figures"].texts(), "base": o["base"] and o["base"].texts()} for o in found[page * PAGE:(page + 1) * PAGE]]}


def report(store: Store, query: Data) -> tuple[str, str, bytes]:
    t = texts(query.get("lang", ""))
    found = chosen(store, query)
    name = f"sellerpilot-{date.today().isoformat()}"
    period = f"{query.get('from') or '…'} – {query.get('to') or '…'}" if query.get("from") or query.get("to") else t["report.allDates"]
    scope = f"{query.get('shop') or t['filter.allShops']}, {period}"
    if query.get("kind") == "csv":
        return f"{name}.csv", "text/csv; charset=utf-8", reports.orders_csv(found, t)
    if query.get("kind") == "xlsx":
        return f"{name}.xlsx", EXCEL, reports.workbook(reports.overview(store, found), found, t, scope)
    if query.get("kind") == "pdf":
        return f"{name}.pdf", "application/pdf", reports.report_pdf(reports.overview(store, found), t, scope.replace("…", "..."))
    raise Refused(404, "notFound")


def template(store: Store, query: Data) -> tuple[str, str, bytes]:
    money_ = Decimal
    rows = [["1001", "2026-01-15", "MUG-01", "Speckled mug", 2, money_("28.00"), money_("0.00"), money_("4.50"), money_("0.00"), "USD", ""], ["1001", "2026-01-15", "BOWL-02", "Breakfast bowl", 1, money_("34.00"), None, None, None, "USD", ""]]
    return "sellerpilot-template.csv", "text/csv; charset=utf-8", write_csv(importer.TEMPLATE, rows)


def own_backup(store: Store, name: object) -> Path:
    found = next((p for p in store.backups() if p.name == name), None)
    if found is None:
        raise InputError("notFound", name)
    return found


def backup_file(store: Store, query: Data) -> tuple[str, str, bytes]:
    found = own_backup(store, query.get("name"))
    return found.name, "application/octet-stream", found.read_bytes()


GET: dict[str, Callable[[Store, Data], Any]] = {
    "/api/state": state,
    "/api/overview": lambda store, query: reports.overview(store, chosen(store, query)),
    "/api/orders": orders,
    "/api/stock": lambda store, query: store.stock_history(query.get("sku", "")),
    "/api/report": report,
    "/api/template": template,
    "/api/backup": backup_file,
}


# ---- writing ----------------------------------------------------------------------------------------


def run_simulation(store: Store, data: Data) -> Data:
    values = {k: money(data.get(k) or 0) for k in ("price", "shipping_charged", "goods", "shipping", "ads")}
    if data.get("shop"):
        rule = store.rule_on(data["shop"], date.today().isoformat())
    else:
        rule = Rule(number(data.get("percent") or 0), money(data.get("fixed") or 0), money(data.get("minimum") or 0), number(data.get("tax_percent") or 0), number(data.get("customs_percent") or 0))
    hundred = Decimal(100)
    return simulate(rule, discount=number(data.get("discount") or 0, maximum=hundred), free_shipping=bool(data.get("free_shipping")), target=number(data.get("target") or 0, maximum=hundred), **values)


def run_desi(store: Store, data: Data) -> Data:
    limit = Decimal(100_000)
    sides = [number(data.get(k), maximum=limit) for k in ("length", "width", "height")]
    return desi(*sides, number(data.get("divisor") or store.settings()["divisor"], maximum=limit), number(data.get("weight") or 0, maximum=limit))


def add_sample(store: Store, data: Data) -> None:
    if not store.is_empty():
        raise InputError("notEmpty")
    sample.fill(store)


POST: dict[str, Callable[[Store, Data], Any]] = {
    "/api/settings": Store.set_settings,
    "/api/shop": Store.save_shop,
    "/api/shop/delete": lambda store, data: store.delete_shop(data.get("name")),
    "/api/product": Store.save_product,
    "/api/product/delete": lambda store, data: store.delete_product(data.get("sku")),
    "/api/cost/delete": lambda store, data: store.delete_cost(data.get("sku"), data.get("valid_from")),
    "/api/stock": lambda store, data: store.change_stock(str(data.get("sku")), data.get("change"), data.get("reason"), data.get("date")),
    "/api/order": lambda store, data: {"id": store.save_order(data)},
    "/api/order/delete": lambda store, data: store.delete_order(identity(data)),
    "/api/import/undo": lambda store, data: store.undo_import(identity(data)),
    "/api/rule": Store.save_rule,
    "/api/ad": Store.save_ad,
    "/api/rate": Store.save_rate,
    "/api/entry/delete": lambda store, data: store.delete_entry(str(data.get("table")), identity(data)),
    "/api/simulate": run_simulation,
    "/api/desi": run_desi,
    "/api/sample": add_sample,
    "/api/clear": lambda store, data: store.clear(),
    "/api/backup": lambda store, data: {"name": store.backup().name},
    "/api/restore": lambda store, data: store.restore(own_backup(store, data.get("name"))),
}


def import_file(store: Store, query: Data, body: bytes) -> Data:
    """The page sends the file twice: once to look at it, once to save it."""
    try:
        options = json.loads(query.get("options") or "{}")
        assert isinstance(options, dict) and isinstance(options.get("mapping") or {}, dict)
    except (ValueError, AssertionError):
        raise Refused(400, "badRequest") from None
    found = importer.read_orders(read_table(body), options)
    entries = found.pop("orders")
    if found["missing"]:
        return found | {"count": 0, "sample": [], "result": None}
    trial = query.get("save") != "1"
    result = store.add_import(query.get("name", ""), entries, query.get("shop") or "", currency(query.get("currency")), trial=trial)
    errors = sorted(found["errors"] + result["errors"], key=lambda e: e["row"])
    if not trial:
        return result | {"errors": errors[:200], "error_count": len(errors)}
    codes = sorted({o["currency"] or currency(query.get("currency")) for o in entries})
    return found | {"count": len(entries), "sample": entries[:8], "currencies": codes, "errors": errors[:50], "error_count": len(errors), "result": {k: result[k] for k in ("added", "skipped", "products")}, "cancelled": sum(o["cancelled"] for o in entries)}


def restore_file(store: Store, query: Data, body: bytes) -> None:
    with tempfile.TemporaryDirectory(prefix="sellerpilot-") as folder:
        path = Path(folder) / "upload.db"
        path.write_bytes(body)
        store.restore(path)


UPLOAD: dict[str, tuple[int, Callable[[Store, Data, bytes], Any]]] = {
    "/api/import": (FILE_LIMIT, import_file),
    "/api/restore/file": (RESTORE_LIMIT, restore_file),
}


# ---- HTTP -------------------------------------------------------------------------------------------


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this option would let a second program take the same port.
    allow_reuse_address = os.name != "nt"

    def __init__(self, store: Store, port: int = PORT):
        super().__init__((HOST, port), Handler)
        self.store = store
        self.names = {f"{HOST}:{self.server_port}", f"localhost:{self.server_port}"}

    def handle_error(self, request: Any, client_address: Any) -> None:
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server: Server
    protocol_version = "HTTP/1.1"
    timeout = 30

    def version_string(self) -> str:
        return "SellerPilot"

    def log_message(self, format: str, *args: Any) -> None:
        pass  # addresses contain search words and shop names

    def do_GET(self) -> None:
        self.answer(self.get)

    def do_POST(self) -> None:
        self.answer(self.post)

    def answer(self, action: Callable[[], None]) -> None:
        self.rest = 0
        try:
            self.guard()
            action()
        except Refused as e:
            self.fail(e.status, e.key)
        except InputError as e:
            self.fail(400, e.key, e.detail)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError, sqlite3.ProgrammingError, sqlite3.InterfaceError) as e:
            print(f"SellerPilot: {self.command} {urlsplit(self.path).path}: {type(e).__name__}", file=sys.stderr)
            self.fail(400, "badRequest")
        except sqlite3.Error as e:
            print(f"SellerPilot: database error: {e}", file=sys.stderr)
            self.fail(500, "database")

    def guard(self) -> None:
        length = self.headers.get("Content-Length", "0")
        if not length.isascii() or not length.isdigit() or self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            raise Refused(400, "badRequest")
        self.rest = int(length)
        origin = self.headers.get("Origin")
        if self.headers.get("Host", "").lower() not in self.server.names or (origin is not None and origin.lower().removeprefix("http://") not in self.server.names) or self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin"):
            raise Refused(403, "forbidden")

    def get(self) -> None:
        url = urlsplit(self.path)
        path = "/index.html" if url.path == "/" else url.path
        if action := GET.get(path):
            result = action(self.server.store, dict(parse_qsl(url.query)))
            if isinstance(result, tuple):
                name, kind, body = result
                self.send(200, kind, body, name)
            else:
                self.json(200, result)
        elif file := FILES.get(unquote(path)):
            self.send(200, TYPES[file.suffix], file.read_bytes())
        else:
            raise Refused(404, "notFound")

    def post(self) -> None:
        url = urlsplit(self.path)
        kind = self.headers.get("Content-Type", "").partition(";")[0].strip().lower()
        if url.path in UPLOAD:
            limit, upload = UPLOAD[url.path]
            body = self.body(kind, "application/octet-stream", limit)
            result = upload(self.server.store, dict(parse_qsl(url.query)), body)
        elif action := POST.get(url.path):
            try:
                data = json.loads(self.body(kind, "application/json", JSON_LIMIT))
            except (ValueError, RecursionError):
                raise Refused(400, "badRequest") from None
            if not isinstance(data, dict):
                raise Refused(400, "badRequest")
            result = action(self.server.store, data)
        else:
            raise Refused(404, "notFound")
        self.json(200, result if result is not None else {"ok": True})

    def body(self, kind: str, wanted: str, limit: int) -> bytes:
        # Other websites cannot send these types without asking first, and nobody answers them.
        if kind != wanted:
            raise Refused(415, "badRequest")
        if self.rest > limit:
            raise Refused(413, "tooLarge")
        body = self.rfile.read(self.rest)
        if len(body) != self.rest:
            self.close_connection = True
            raise Refused(400, "badRequest")
        self.rest = 0
        return body

    def fail(self, status: int, key: str, detail: str = "") -> None:
        # Windows drops the answer if the body was not read.
        if self.rest > RESTORE_LIMIT:
            self.close_connection = True
            self.rest = 0
        while self.rest > 0:
            part = self.rfile.read(min(self.rest, 65536))
            if not part:
                break
            self.rest -= len(part)
        self.json(status, {"error": key, "detail": detail[:200]})

    def json(self, status: int, data: Any) -> None:
        self.send(status, TYPES[".json"], json.dumps(data, default=plain, ensure_ascii=False).encode("utf-8", "replace"))

    def send(self, status: int, kind: str, body: bytes, download: str = "") -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{download}"')
        self.end_headers()
        self.wfile.write(body)


# ---- start ------------------------------------------------------------------------------------------


def ledger_path() -> Path:
    if own := os.environ.get("SELLERPILOT_DB"):
        return Path(own)
    program = Path(__file__).resolve().parent.parent
    # Next to the unpacked program; an installed package has no such place.
    return (program if (program / "pyproject.toml").is_file() else Path.home() / "SellerPilot") / "data" / "sellerpilot.db"


def open_server(store: Store, port: int) -> Server:
    for candidate in range(port, port + 20):
        try:
            return Server(store, candidate)
        except OSError:
            continue
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        free = probe.getsockname()[1]
    return Server(store, free)


def main() -> int:
    path = ledger_path()
    try:
        store = Store(path)
    except (InputError, sqlite3.Error, OSError) as e:
        key = e.key if isinstance(e, InputError) else type(e).__name__
        print(f"SellerPilot cannot open this ledger ({key}): {path}\nNothing was changed. Move the file away or restore a backup.", file=sys.stderr)
        return 1
    try:
        today = f"sellerpilot-{date.today():%Y%m%d}"
        if not store.is_empty() and not any(p.name.startswith(today) for p in store.backups()):
            store.backup()
        server = open_server(store, int(os.environ.get("SELLERPILOT_PORT", PORT)))
        address = f"http://{HOST}:{server.server_port}/"
        print(f"SellerPilot {__version__}: {address}\nLedger: {path}\nPress Ctrl+C to stop.", flush=True)
        if os.environ.get("SELLERPILOT_NO_BROWSER") != "1":
            threading.Timer(0.3, webbrowser.open, [address]).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

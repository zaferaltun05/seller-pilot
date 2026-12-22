from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from . import __version__
from .csv_io import (
    ETSY_TEMPLATE_CSV,
    SHOPIFY_TEMPLATE_CSV,
    export_orders_csv,
    import_orders_csv,
)
from .finance import D, calculate_desi, simulate_discount
from .store import SellerStore

WEB_DIR = Path(__file__).resolve().parent / "web"
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
MAX_BODY_BYTES = 10 * 1024 * 1024


class SellerPilotServer(ThreadingHTTPServer):
    store: SellerStore
    allowed_hosts: set[str]
    allowed_origins: set[str]


class SellerPilotHandler(BaseHTTPRequestHandler):
    server: SellerPilotServer

    def log_message(self, format: str, *args: Any) -> None:
        if os.environ.get("SELLERPILOT_QUIET") != "1":
            super().log_message(format, *args)

    def _check_security(self, require_json: bool = False) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        if host and host not in self.server.allowed_hosts:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden Host header."})
            return False
        origin = (self.headers.get("Origin") or "").strip().lower()
        if origin and origin not in self.server.allowed_origins:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden Origin header."})
            return False
        if require_json:
            ctype = (self.headers.get("Content-Type") or "").lower()
            if not ctype.startswith("application/json"):
                self._send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Content-Type must be application/json."})
                return False
        return True

    def _send_json(self, status: int, data: Any) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, status: int, content_type: str, data: bytes, filename: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> tuple[dict[str, Any] | None, int | None, str | None]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > MAX_BODY_BYTES:
            return None, HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Request body exceeds 10 MB limit."
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            parsed = json.loads(raw.decode("utf-8"))
            if not isinstance(parsed, dict):
                return None, HTTPStatus.BAD_REQUEST, "Expected JSON object."
            return parsed, None, None
        except Exception:
            return None, HTTPStatus.BAD_REQUEST, "Malformed JSON payload."

    def do_GET(self) -> None:
        if not self._check_security(require_json=False):
            return
        path = urlparse(self.path).path

        if path == "/api/dashboard":
            payload = self.server.store.get_dashboard()
            payload["version"] = __version__
            self._send_json(HTTPStatus.OK, payload)
            return

        if path == "/api/export/orders.csv":
            csv_text = export_orders_csv(self.server.store)
            self._send_bytes(HTTPStatus.OK, "text/csv; charset=utf-8", csv_text.encode("utf-8"), "sellerpilot-orders.csv")
            return

        if path == "/api/templates/etsy.csv":
            self._send_bytes(HTTPStatus.OK, "text/csv; charset=utf-8", ETSY_TEMPLATE_CSV.encode("utf-8"), "etsy-orders-template.csv")
            return

        if path == "/api/templates/shopify.csv":
            self._send_bytes(HTTPStatus.OK, "text/csv; charset=utf-8", SHOPIFY_TEMPLATE_CSV.encode("utf-8"), "shopify-orders-template.csv")
            return

        if path in ("/logo.svg", "/icon.svg"):
            asset_file = ASSETS_DIR / path.lstrip("/")
            if asset_file.exists():
                self._send_bytes(HTTPStatus.OK, "image/svg+xml", asset_file.read_bytes())
                return

        rel = "index.html" if path == "/" else path.lstrip("/")
        web_root = str(WEB_DIR.resolve()) + os.sep
        candidate = (WEB_DIR / rel).resolve()
        if str(candidate).startswith(web_root) and candidate.is_file():
            ctype, _ = mimetypes.guess_type(str(candidate))
            self._send_bytes(HTTPStatus.OK, ctype or "application/octet-stream", candidate.read_bytes())
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:
        if not self._check_security(require_json=True):
            return
        payload, err_status, err_msg = self._read_json()
        if err_status is not None or payload is None:
            self._send_json(err_status or HTTPStatus.BAD_REQUEST, {"error": err_msg or "Bad request"})
            return

        path = urlparse(self.path).path
        try:
            if path == "/api/products":
                prod = self.server.store.upsert_product(payload)
                self._send_json(HTTPStatus.OK, {"ok": True, "product": prod})
                return

            if path == "/api/products/stock":
                prod = self.server.store.adjust_stock(
                    str(payload.get("sku", "")),
                    int(payload.get("delta", 0)),
                    str(payload.get("reason", "manual")),
                )
                self._send_json(HTTPStatus.OK, {"ok": True, "product": prod})
                return

            if path == "/api/orders":
                ok, res = self.server.store.create_order(payload, allow_duplicate=False)
                if not ok:
                    self._send_json(HTTPStatus.CONFLICT, {"ok": False, "error": res})
                    return
                self._send_json(HTTPStatus.OK, {"ok": True, "order": res})
                return

            if path == "/api/fee-rules":
                rule = self.server.store.upsert_fee_rule(payload)
                self._send_json(HTTPStatus.OK, {"ok": True, "rule": rule})
                return

            if path == "/api/import/csv":
                csv_text = str(payload.get("csv_text", ""))
                summary = import_orders_csv(self.server.store, csv_text)
                self._send_json(HTTPStatus.OK, {"ok": True, **summary})
                return

            if path == "/api/simulate":
                shop = str(payload.get("shop", "Etsy"))
                rule = self.server.store.get_fee_rule_for_shop(shop)
                sim = simulate_discount(
                    base_price=D(payload.get("base_price", "28.00")),
                    discount_pct=D(payload.get("discount_pct", "0")),
                    shipping_charged=D(payload.get("shipping_charged", "4.50")),
                    free_shipping=bool(payload.get("free_shipping", False)),
                    unit_cost=D(payload.get("unit_cost", "9.50")),
                    shipping_cost=D(payload.get("shipping_cost", "4.80")),
                    rule=rule,
                    ad_cost=D(payload.get("ad_cost", "2.00")),
                )
                self._send_json(HTTPStatus.OK, {"ok": True, "simulation": sim})
                return

            if path == "/api/desi":
                desi = calculate_desi(
                    D(payload.get("length_cm", "30")),
                    D(payload.get("width_cm", "20")),
                    D(payload.get("height_cm", "15")),
                    D(payload.get("divisor", "3000")),
                )
                self._send_json(HTTPStatus.OK, {"ok": True, "desi": f"{desi:.2f}"})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})


def create_server(host: str = "127.0.0.1", port: int = 47880, db_path: Path | str | None = None) -> SellerPilotServer:
    resolved_db = Path(db_path) if db_path else Path(os.environ.get("SELLERPILOT_DB", Path.cwd() / "data" / "sellerpilot.db"))
    srv = SellerPilotServer((host, port), SellerPilotHandler)
    srv.store = SellerStore(resolved_db)
    actual_port = srv.server_address[1]
    srv.allowed_hosts = {f"127.0.0.1:{actual_port}", f"localhost:{actual_port}"}
    srv.allowed_origins = {f"http://127.0.0.1:{actual_port}", f"http://localhost:{actual_port}"}
    return srv


def main() -> None:
    host = os.environ.get("SELLERPILOT_HOST", "127.0.0.1")
    port = int(os.environ.get("SELLERPILOT_PORT", "47880"))
    server = create_server(host, port)
    print(f"SellerPilot Ledger running at http://{host}:{server.server_address[1]}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import re
import threading

import pytest

from sellerpilot import __version__
from sellerpilot.server import GET, HOST, POST, WEB, Server


@pytest.fixture
def server(store):
    result = Server(store, 0)
    thread = threading.Thread(target=result.serve_forever, kwargs={"poll_interval": 0.01})
    thread.start()
    yield result
    result.shutdown()
    result.server_close()
    thread.join()


@pytest.fixture
def ask(server):
    def send(method, path, body=None, headers=None, raw=False):
        connection = HTTPConnection(HOST, server.server_port, timeout=10)
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
            headers = {"Content-Type": "application/json"} | (headers or {})
        connection.request(method, path, body, headers or {})
        answer = connection.getresponse()
        data = answer.read()
        connection.close()
        return answer.status, answer.headers if raw else None, data if raw else json.loads(data)

    return send


def test_a_ledger_over_http(ask):
    assert ask("GET", "/api/state")[2]["version"] == __version__
    assert ask("POST", "/api/sample", {})[0] == 200
    assert ask("POST", "/api/sample", {})[2]["error"] == "notEmpty"
    assert ask("GET", "/api/overview")[2]["total"]["orders"] == 63
    page = ask("GET", "/api/orders?page=99")[2]
    assert (page["count"], page["page"], page["pages"], len(page["orders"])) == (64, 1, 2, 14)
    one = page["orders"][0]
    assert ask("POST", "/api/order/delete", {"id": one["id"]})[0] == 200
    assert ask("GET", "/api/orders")[2]["count"] == 63
    for kind, start in (("pdf", b"%PDF"), ("xlsx", b"PK"), ("csv", b"\xef\xbb\xbf")):
        status, headers, data = ask("GET", f"/api/report?kind={kind}&lang=tr", raw=True)
        assert status == 200 and data.startswith(start) and headers["Content-Disposition"].endswith(f'.{kind}"')


def test_import_is_shown_before_it_is_saved(ask):
    body = "Order,Date,SKU,Amount\n1,2026-01-02,A,5.00\n".encode()
    kind = {"Content-Type": "application/octet-stream"}
    status, _, data = ask("POST", "/api/import?shop=New&currency=USD&name=a.csv", body, kind)
    assert status == 200 and data["result"] == {"added": 1, "skipped": 0, "products": 1}
    assert ask("GET", "/api/state")[2]["empty"]
    assert ask("POST", "/api/import?shop=New&currency=USD&name=a.csv&save=1", body, kind)[2]["added"] == 1
    assert ask("POST", "/api/import?shop=New&currency=USD&options=[]", body, kind)[0] == 400
    assert ask("POST", "/api/import?shop=New&currency=USD", b"PKx", kind)[2]["error"] == "badFile"


def test_backup_download_and_restore(ask):
    ask("POST", "/api/sample", {})
    before = ask("GET", "/api/overview")[2]
    name = ask("POST", "/api/backup", {})[2]["name"]
    data = ask("GET", f"/api/backup?name={name}", raw=True)[2]
    assert ask("POST", "/api/clear", {})[0] == 200
    assert ask("POST", "/api/restore/file", data, {"Content-Type": "application/octet-stream"})[0] == 200
    assert ask("GET", "/api/overview")[2] == before
    for bad in ("../ledger.db", "..%5Cledger.db", "", "none"):
        assert ask("GET", f"/api/backup?name={bad}")[0] == 400


@pytest.mark.parametrize("headers", [{"Host": "example.com"}, {"Host": ""}, {"Origin": "https://example.com"}, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"}])
def test_other_websites_are_refused(ask, headers):
    assert ask("GET", "/api/state", headers=headers)[0] == 403
    assert ask("POST", "/api/clear", {}, headers)[0] == 403


def test_a_request_without_host_is_refused(server):
    connection = HTTPConnection(HOST, server.server_port, timeout=10)
    connection.putrequest("GET", "/api/state", skip_host=True)
    connection.endheaders()
    assert connection.getresponse().status == 403
    connection.close()


def test_wrong_requests_are_refused(ask):
    assert ask("POST", "/api/clear", b"{}", {"Content-Type": "text/plain"})[0] == 415
    assert ask("POST", "/api/import", b"{}", {"Content-Type": "application/json"})[0] == 415
    for body in (b"", b"[]", b"{", b"\xff", b"[" * 100_000):
        assert ask("POST", "/api/settings", body, {"Content-Type": "application/json"})[0] == 400
    assert ask("POST", "/api/settings", b" " * (3 * 1024 * 1024), {"Content-Type": "application/json"})[0] == 413
    for length in ("-1", "x", "+5"):
        assert ask("POST", "/api/settings", b"", {"Content-Length": length, "Content-Type": "application/json"})[0] == 400
    for path in ("/../store.py", "/%2e%2e/store.py", "/..%5cstore.py", "/api/none", "/locales"):
        assert ask("GET", path)[0] == 404
    assert ask("POST", "/api/none", {})[0] == 404


def test_strange_values_never_break_the_server(ask):
    keys = ("id", "name", "old", "sku", "shop", "number", "date", "currency", "lines", "change", "table", "percent", "price", "length", "theme", "valid_from", "amount", "first", "last", "source", "target", "rate")
    for value in (None, [], {}, 5, "x", True, "9" * 500, "\ud800"):
        for path in POST:
            assert ask("POST", path, dict.fromkeys(keys, value))[0] in (200, 400), (path, value)
    for path in GET:
        assert ask("GET", f"{path}?shop=%00&from=x&page=-1&kind=x&sku=%FF", raw=True)[0] in (200, 400, 404)
    assert ask("GET", "/api/state")[0] == 200


def test_the_page_may_run_only_its_own_code(ask):
    status, headers, _ = ask("GET", "/", raw=True)
    assert status == 200 and "script-src 'self'" in headers["Content-Security-Policy"] and "unsafe" not in headers["Content-Security-Policy"]
    assert headers["X-Content-Type-Options"] == "nosniff"
    code = "".join(p.read_text(encoding="utf-8") for p in WEB.glob("*.js"))
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(", code)


def test_many_requests_at_once(ask):
    ask("POST", "/api/sample", {})

    def stock():
        return next(p["stock"] for p in ask("GET", "/api/state")[2]["products"] if p["sku"] == "MUG-01")

    def work(i):
        return ask("GET", "/api/overview")[0] if i % 3 else ask("POST", "/api/stock", {"sku": "MUG-01", "change": "1"})[0]

    before = stock()
    with ThreadPoolExecutor(8) as pool:
        assert set(pool.map(work, range(60))) == {200}
    assert stock() - before == 20


def test_both_languages_are_complete():
    en, tr = (json.loads((WEB / "locales" / f"{c}.json").read_text(encoding="utf-8")) for c in ("en", "tr"))
    assert en.keys() == tr.keys()
    for key in en:
        assert sorted(re.findall(r"\{\w+\}", en[key])) == sorted(re.findall(r"\{\w+\}", tr[key])), key
        assert en[key].strip() and tr[key].strip()
    code = "".join(p.read_text(encoding="utf-8") for p in WEB.glob("*.js"))
    python = "".join(p.read_text(encoding="utf-8") for p in Path(__file__).parent.parent.joinpath("sellerpilot").glob("*.py"))
    used = {*re.findall(r"\bt\('([\w.]+)'", code), *("error." + k for k in re.findall(r'(?:InputError|Refused)\((?:\d+, )?"(\w+)"', python))}
    assert used <= en.keys(), used - en.keys()

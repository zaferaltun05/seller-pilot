import json
import threading
import urllib.error
import urllib.request

from sellerpilot.server import WEB_DIR, create_server


def test_en_tr_locale_key_parity():
    en = json.loads((WEB_DIR / "locales" / "en.json").read_text(encoding="utf-8"))
    tr = json.loads((WEB_DIR / "locales" / "tr.json").read_text(encoding="utf-8"))
    assert sorted(en.keys()) == sorted(tr.keys())
    for k in en:
        assert en[k].strip() and tr[k].strip()


def test_http_server_security_dashboard_and_simulation(tmp_path):
    server = create_server("127.0.0.1", 0, db_path=tmp_path / "sp.db")
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        # 1. Dashboard loads
        with opener.open(f"{base}/api/dashboard") as r:
            dash = json.loads(r.read().decode("utf-8"))
        assert dash["kpis"]["order_count"] == 4

        # 2. Foreign Origin refused (403)
        evil = urllib.request.Request(
            f"{base}/api/simulate",
            data=b"{}",
            headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
            method="POST",
        )
        try:
            opener.open(evil)
            assert False, "Expected 403"
        except urllib.error.HTTPError as e:
            assert e.code == 403

        # 3. Wrong Content-Type refused (415)
        bad_ct = urllib.request.Request(
            f"{base}/api/simulate",
            data=b"{}",
            headers={"Content-Type": "text/plain"},
            method="POST",
        )
        try:
            opener.open(bad_ct)
            assert False, "Expected 415"
        except urllib.error.HTTPError as e:
            assert e.code == 415

        # 4. Malformed JSON refused (400)
        bad_json = urllib.request.Request(
            f"{base}/api/simulate",
            data=b"{broken",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            opener.open(bad_json)
            assert False, "Expected 400"
        except urllib.error.HTTPError as e:
            assert e.code == 400

        # 5. Valid simulation + Etsy template download
        sim_req = urllib.request.Request(
            f"{base}/api/simulate",
            data=json.dumps({"shop": "Etsy", "base_price": "28.00", "discount_pct": "20", "free_shipping": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(sim_req) as r:
            sim = json.loads(r.read().decode("utf-8"))
        assert sim["ok"] is True
        assert sim["simulation"]["discounted_price"] == "22.40"

        with opener.open(f"{base}/api/templates/etsy.csv") as r:
            assert "Order ID" in r.read().decode("utf-8")
    finally:
        server.shutdown()
        server.server_close()

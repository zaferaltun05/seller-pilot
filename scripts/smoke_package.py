"""Unpack SellerPilot portable zip into an empty temp folder, launch it, and verify /api/dashboard."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent.parent
ZIP_PATH = ROOT / "releases" / "v1.0.0" / "SellerPilot-v1.0.0-portable.zip"


def main() -> None:
    assert ZIP_PATH.exists(), f"Missing package: {ZIP_PATH}"
    with tempfile.TemporaryDirectory(prefix="sellerpilot-smoke-") as tmp:
        tmp_path = Path(tmp)
        with zipfile.ZipFile(ZIP_PATH, "r") as zf:
            zf.extractall(tmp_path)

        env = os.environ.copy()
        env["SELLERPILOT_PORT"] = "47889"
        env["SELLERPILOT_HOST"] = "127.0.0.1"
        env["SELLERPILOT_QUIET"] = "1"
        env["SELLERPILOT_DB"] = str(tmp_path / "data" / "sellerpilot.db")

        proc = subprocess.Popen(
            [sys.executable, "-m", "sellerpilot.server"],
            cwd=str(tmp_path),
            env=env,
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            ok = False
            for _ in range(30):
                time.sleep(0.2)
                try:
                    with opener.open("http://127.0.0.1:47889/api/dashboard", timeout=2) as r:
                        data = json.loads(r.read().decode("utf-8"))
                        assert data["kpis"]["order_count"] == 4
                        ok = True
                        break
                except Exception:
                    pass
            assert ok, "Unpacked SellerPilot package failed to respond on /api/dashboard"
            print("SMOKE PASS: SellerPilot portable zip starts from empty folder and serves SQLite ledger.")
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    main()

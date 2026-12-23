"""Unpacks the ZIP into an empty folder, starts it there, and uses it over HTTP."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    [target] = (ROOT / "releases").glob("v*/SellerPilot-*-portable.zip")
    digest, name = (target.parent / "SHA256SUMS.txt").read_text(encoding="utf-8").split()
    assert name == target.name and digest == hashlib.sha256(target.read_bytes()).hexdigest(), "wrong checksum"
    with tempfile.TemporaryDirectory(prefix="sellerpilot smoke ") as folder:
        with zipfile.ZipFile(target) as book:
            book.extractall(folder)
        [program] = Path(folder).iterdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith(("SELLERPILOT", "PYTHON"))} | {"SELLERPILOT_NO_BROWSER": "1", "SELLERPILOT_PORT": "0"}
        process = subprocess.Popen([sys.executable, "-m", "sellerpilot"], cwd=program, env=env, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            address = re.search(r"http:\S+", process.stdout.readline())[0]
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

            def ask(path: str, data: dict | None = None) -> bytes:
                body = None if data is None else json.dumps(data).encode()
                with opener.open(urllib.request.Request(address + path, body, {"Content-Type": "application/json"}), timeout=10) as answer:
                    return answer.read()

            for path in ("", "app.js", "ui.js", "chart.js", "styles.css", "logo.svg", "icon.svg", "locales/en.json", "locales/tr.json"):
                assert ask(path), path
            ask("api/sample", {})
            assert json.loads(ask("api/overview"))["total"]["orders"] == 63
            assert ask("api/report?kind=pdf").startswith(b"%PDF") and ask("api/report?kind=xlsx").startswith(b"PK")
            assert (program / "data" / "sellerpilot.db").is_file(), "the ledger is not next to the program"
        finally:
            process.terminate()
            process.wait(timeout=10)
    print("The package starts from an empty folder, calculates and writes reports.")


if __name__ == "__main__":
    main()

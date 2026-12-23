"""Builds the portable ZIP and SHA256SUMS.txt in releases/."""
from __future__ import annotations

import hashlib
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sellerpilot import __version__  # noqa: E402

FOLDER = ROOT / "releases" / f"v{__version__}"
NAME = f"SellerPilot-v{__version__}"
FILES = ["start-sellerpilot.cmd", "start-sellerpilot.sh", "pyproject.toml", "LICENSE", "README.md", "README.tr.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "THIRD_PARTY_NOTICES.md"]


def main() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    target = FOLDER / f"{NAME}-portable.zip"
    inside = [p for folder in ("sellerpilot", "docs") for p in sorted((ROOT / folder).rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as book:
        for path in [*(ROOT / name for name in FILES), *inside]:
            # A fixed time gives the same ZIP for the same files.
            entry = zipfile.ZipInfo(f"{NAME}/{path.relative_to(ROOT).as_posix()}", (2026, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = (0o755 if path.suffix == ".sh" else 0o644) << 16
            book.writestr(entry, path.read_bytes())
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (FOLDER / "SHA256SUMS.txt").write_text(f"{digest}  {target.name}\n", encoding="utf-8", newline="\n")
    print(f"{target.relative_to(ROOT)}: {target.stat().st_size / 1024:.0f} KB, {digest}")


if __name__ == "__main__":
    main()

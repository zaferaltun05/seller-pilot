"""A small PDF writer: text and boxes with the built-in Helvetica, including the Turkish letters."""
from __future__ import annotations

import unicodedata
import zlib

WIDTH, HEIGHT, EDGE = 595, 842, 46
WIDTHS = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, *[556] * 10, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584]
# The six letters in which Windows-1254 differs from the encoding that PDF knows.
TURKISH = "/Differences [208 /Gbreve 221 /Idotaccent 222 /Scedilla 240 /gbreve 253 /dotlessi 254 /scedilla]"
INK, FAINT = "0.09 0.14 0.11", "0.29 0.37 0.33"


def width(text: str, size: float, bold: bool = False) -> float:
    total = 0.0
    for char in text:
        base = "i" if char == "ı" else unicodedata.normalize("NFD", char)[0]
        one = WIDTHS[ord(base) - 32] if 32 <= ord(base) < 127 else 556
        total += one * 1.06 if bold and char.isalpha() else one  # digits are equally wide in both fonts
    return total * size / 1000


def fit(text: str, space: float, size: float, bold: bool = False) -> str:
    if width(text, size, bold) <= space:
        return text
    while text and width(text + "...", size, bold) > space:
        text = text[:-1]
    return text.rstrip() + "..."


class Pdf:
    def __init__(self, title: str, footer: str):
        self.title, self.footer = title, footer
        self.pages: list[list[str]] = []
        self.new_page()

    def new_page(self) -> None:
        self.page: list[str] = []
        self.pages.append(self.page)
        self.y = HEIGHT - EDGE

    def need(self, space: float) -> bool:
        """Starts a new page if the space is not there."""
        if self.y - space > EDGE + 10:
            return False
        self.new_page()
        return True

    def text(self, x: float, y: float, text: str, size: float = 9, *, bold: bool = False, right: bool = False, color: str = INK) -> None:
        if right:
            x -= width(text, size, bold)
        raw = text.encode("cp1254", "replace").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)").decode("latin-1")
        self.page.append(f"BT {color} rg /F{2 if bold else 1} {size} Tf {x:.2f} {y:.2f} Td ({raw}) Tj ET")

    def box(self, x: float, y: float, w: float, h: float, color: str) -> None:
        self.page.append(f"{color} rg {x:.2f} {y:.2f} {w:.2f} {h:.2f} re f")

    def heading(self, text: str) -> None:
        self.need(90)
        self.y -= 28
        self.text(EDGE, self.y, text, 12, bold=True)
        self.y -= 6

    def paragraph(self, text: str, size: float = 9) -> None:
        line = ""
        for word in [*text.split(), None]:
            if word is not None and width(f"{line} {word}", size) <= WIDTH - 2 * EDGE:
                line = f"{line} {word}".strip()
                continue
            self.need(size + 5)
            self.y -= size + 5
            self.text(EDGE, self.y, line, size)
            line = word or ""

    def table(self, header: list[str], rows: list[list[str]], shares: list[float], *, last_bold: bool = False) -> None:
        """The first column is text on the left, all others are numbers on the right."""
        space = WIDTH - 2 * EDGE
        ends, x = [], float(EDGE)
        for part in shares:
            x += space * part / sum(shares)
            ends.append(x)

        def line(cells: list[str], bold: bool) -> None:
            self.y -= 16
            for i, cell in enumerate(cells):
                begin = ends[i - 1] if i else EDGE
                room = ends[i] - begin - 8
                size = 8.5
                if i == 0:
                    self.text(begin + 4, self.y, fit(cell, room, size, bold), size, bold=bold)
                    continue
                while size > 4 and width(cell, size, bold) > room:  # numbers get smaller, they are never cut
                    size -= 0.5
                self.text(ends[i] - 4, self.y, cell, size, bold=bold, right=True)

        def head() -> None:
            self.box(EDGE, self.y - 20.5, space, 16.5, "0.92 0.94 0.90")
            line(header, True)
            self.y -= 3

        self.need(60)
        head()
        for i, row in enumerate(rows):
            if self.need(18):
                head()
            line(row, last_bold and i == len(rows) - 1)
            self.box(EDGE, self.y - 4.5, space, 0.4, "0.80 0.85 0.78")

    def bytes(self) -> bytes:
        objects: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
        for name in ("Helvetica", "Helvetica-Bold"):
            objects.append(f"<< /Type /Font /Subtype /Type1 /BaseFont /{name} /Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding {TURKISH} >> >>".encode())
        kids = []
        for number, self.page in enumerate(self.pages, 1):
            self.text(EDGE, EDGE - 14, self.footer, 7.5, color=FAINT)
            self.text(WIDTH - EDGE, EDGE - 14, f"{number} / {len(self.pages)}", 7.5, right=True, color=FAINT)
            stream = zlib.compress("\n".join(self.page).encode("latin-1"))
            objects.append(b"<< /Length %d /Filter /FlateDecode >>\nstream\n%s\nendstream" % (len(stream), stream))
            objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {WIDTH} {HEIGHT}] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {len(objects)} 0 R >>".encode())
            kids.append(f"{len(objects)} 0 R")
        objects[1] = f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(kids)}] >>".encode()
        objects.append(b"<< /Title <" + (b"\xfe\xff" + self.title.encode("utf-16-be")).hex().encode() + b"> /Producer (SellerPilot) >>")
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        places = []
        for i, body in enumerate(objects, 1):
            places.append(len(out))
            out += b"%d 0 obj\n%s\nendobj\n" % (i, body)
        start = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % p for p in places)
        out += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, len(objects), start)
        return bytes(out)

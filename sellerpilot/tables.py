"""Reads and writes CSV and Excel files with the standard library only. Files are untrusted input."""
from __future__ import annotations

import csv
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import io
import re
from typing import Iterable, Iterator
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
import zipfile

from .finance import InputError

Cell = str | Decimal
MAX_ROWS = 200_000
MAX_COLUMNS = 200
MAX_XML = 300 * 1024 * 1024


def read_table(data: bytes) -> list[tuple[int, list[Cell]]]:
    """All rows that are not empty, with their line number. The content decides the type, not the file name."""
    if not data.strip(b"\0 \r\n\t"):
        raise InputError("emptyFile")
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise InputError("protectedFile" if "EncryptedPackage".encode("utf-16-le") in data else "oldExcel")
    rows = _read_xlsx(data) if data.startswith(b"PK") else _read_csv(data)
    result = []
    for line, row in rows:
        if len(row) > MAX_COLUMNS:
            raise InputError("tooManyColumns", MAX_COLUMNS)
        if any(cell != "" for cell in row):
            result.append((line, row))
            if len(result) > MAX_ROWS:
                raise InputError("tooManyRows", MAX_ROWS)
    if not result:
        raise InputError("emptyFile")
    return result


# ---- CSV --------------------------------------------------------------------------------------------


def decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1254"]  # Turkish Excel saves Windows-1254
    for encoding in encodings:
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\0" not in text:
            return text
    raise InputError("badFile")


def _read_csv(data: bytes) -> Iterator[tuple[int, list[Cell]]]:
    text = decode(data)
    head = text.lstrip("\r\n").partition("\n")[0]
    delimiter = max(",;\t|", key=lambda d: len(next(csv.reader([head], delimiter=d), [])))
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    line = 1
    try:
        for row in reader:
            yield line, [cell.strip() for cell in row]
            line = reader.line_num + 1
    except csv.Error:
        raise InputError("badLine", line) from None


def write_csv(header: list[str], rows: Iterable[list], *, turkish: bool = False) -> bytes:
    """Text that a spreadsheet would run as a formula gets an apostrophe in front."""
    out = io.StringIO(newline="")
    writer = csv.writer(out, delimiter=";" if turkish else ",")

    def cell(value: object) -> str:
        if isinstance(value, Decimal):
            return str(value).replace(".", ",") if turkish else str(value)
        text = str(value if value is not None else "")
        return "'" + text if isinstance(value, str) and text.startswith(("=", "+", "-", "@", "\t", "\r")) else text

    writer.writerow(map(cell, header))
    writer.writerows([cell(v) for v in row] for row in rows)
    return out.getvalue().encode("utf-8-sig")


# ---- Excel ------------------------------------------------------------------------------------------

DATE_FORMATS = {*range(14, 23), *range(27, 37), *range(45, 48), *range(50, 59)}


def _tag(element: ET.Element) -> str:
    return element.tag.rpartition("}")[2]


def _read_xlsx(data: bytes) -> Iterator[tuple[int, list[Cell]]]:
    try:
        book = zipfile.ZipFile(io.BytesIO(data))
        names = set(book.namelist())

        def member(name: str) -> bytes:
            with book.open(name) as f:
                content = f.read(MAX_XML + 1)
            if len(content) > MAX_XML:
                raise InputError("tooLarge")
            # A workbook never declares entities; refusing them keeps out expansion attacks.
            if b"<!DOCTYPE" in content[:100_000].replace(b"\0", b""):
                raise InputError("badFile")
            return content

        if "xl/workbook.xml" not in names:
            raise InputError("badFile")
        workbook = ET.fromstring(member("xl/workbook.xml"))
        sheets = [e for e in workbook.iter() if _tag(e) == "sheet"]
        start = date(1904, 1, 1) if any(_tag(e) == "workbookPr" and e.get("date1904") in ("1", "true") for e in workbook.iter()) else date(1899, 12, 30)
        targets = {e.get("Id"): e.get("Target", "") for e in ET.fromstring(member("xl/_rels/workbook.xml.rels"))}
        visible = next((s for s in sheets if s.get("state", "visible") == "visible"), sheets[0])
        target = targets[next(v for k, v in visible.attrib.items() if k.endswith("}id"))]
        path = target.lstrip("/") if target.startswith("/") else "xl/" + target

        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            for item in ET.fromstring(member("xl/sharedStrings.xml")):
                shared.append(_rich_text(item))
        dates = _date_styles(ET.fromstring(member("xl/styles.xml"))) if "xl/styles.xml" in names else set()

        number = 0
        for _, row in ET.iterparse(io.BytesIO(member(path))):
            if _tag(row) != "row":
                continue
            number = int(row.get("r", number + 1))
            cells: list[Cell] = []
            for c in row:
                if _tag(c) != "c":
                    continue
                column = _column(c.get("r", "")) if c.get("r") else len(cells)
                if column >= MAX_COLUMNS:
                    continue
                cells.extend([""] * (column - len(cells)))
                cells.append(_cell(c, shared, dates, start))
            row.clear()
            yield number, cells
    except InputError:
        raise
    except RuntimeError:  # zipfile: "File is encrypted"
        raise InputError("protectedFile") from None
    except (zipfile.BadZipFile, ET.ParseError, KeyError, IndexError, StopIteration, ValueError, OverflowError, NotImplementedError, EOFError, OSError, zipfile.LargeZipFile):
        raise InputError("badFile") from None
    except Exception as e:
        if type(e).__module__ in ("zlib", "lzma", "_lzma"):
            raise InputError("badFile") from None
        raise


def _rich_text(item: ET.Element) -> str:
    """Text of a cell without the reading aids of East Asian languages."""
    parts = []
    for child in item:
        if _tag(child) == "t":
            parts.append(child.text or "")
        elif _tag(child) == "r":
            parts.extend(t.text or "" for t in child if _tag(t) == "t")
    return "".join(parts).strip()


def _date_styles(styles: ET.Element) -> set[int]:
    own = {}
    for e in styles.iter():
        if _tag(e) == "numFmt":
            code = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", e.get("formatCode", ""))
            own[int(e.get("numFmtId", 0))] = bool(re.search(r"[dmy]", code, re.I))
    formats = next((e for e in styles if _tag(e) == "cellXfs"), [])
    return {i for i, xf in enumerate(formats) if own.get(f := int(xf.get("numFmtId", 0)), f in DATE_FORMATS)}


def _column(reference: str) -> int:
    letters = re.match(r"[A-Z]{1,3}", reference)
    if not letters:
        raise InputError("badFile")
    result = 0
    for letter in letters[0]:
        result = result * 26 + ord(letter) - 64
    return result - 1


def _cell(c: ET.Element, shared: list[str], dates: set[int], start: date) -> Cell:
    kind = c.get("t", "n")
    if kind == "inlineStr":
        return next((_rich_text(e) for e in c if _tag(e) == "is"), "")
    value = next((e.text or "" for e in c if _tag(e) == "v"), "").strip()
    if not value or kind == "e":
        return ""
    if kind == "s":
        return shared[int(value)]
    if kind in ("str", "d", "b"):
        return value
    try:
        amount = Decimal(value)
    except InvalidOperation:
        raise InputError("badFile") from None
    if not amount.is_finite() or abs(amount) > Decimal(10) ** 15:
        return value
    if int(c.get("s", 0)) in dates:
        return (start + timedelta(days=int(amount))).isoformat()
    return amount


XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
RELATIONS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006"


def write_xlsx(sheets: list[tuple[str, list[str], Iterable[list]]]) -> bytes:
    """Decimal and int become numbers, date a date, everything else text and never a formula."""

    def cell(value: object, style: int | None = None) -> str:
        if value is None or value == "":
            return "<c/>"
        if isinstance(value, Decimal):
            money = value.as_tuple().exponent == -2  # exchange rates have more places
            return f'<c s="{1 if money else 0}"><v>{value:f}</v></c>'
        if isinstance(value, date):
            return f'<c s="3"><v>{(value - date(1899, 12, 30)).days}</v></c>'
        if isinstance(value, int):
            return f"<c><v>{value}</v></c>"
        text = escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", str(value))[:32767])
        return f'<c t="inlineStr"{f" s={chr(34)}{style}{chr(34)}" if style else ""}><is><t xml:space="preserve">{text}</t></is></c>'

    out = io.BytesIO()
    count = range(1, len(sheets) + 1)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr("[Content_Types].xml", XML + f'<Types xmlns="{PACKAGE}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in count) + "</Types>")
        book.writestr("_rels/.rels", XML + f'<Relationships xmlns="{PACKAGE}/relationships"><Relationship Id="rId1" Type="{RELATIONS}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        book.writestr("xl/_rels/workbook.xml.rels", XML + f'<Relationships xmlns="{PACKAGE}/relationships">' + "".join(f'<Relationship Id="rId{i}" Type="{RELATIONS}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in count) + f'<Relationship Id="rId{len(sheets) + 1}" Type="{RELATIONS}/styles" Target="styles.xml"/></Relationships>')
        book.writestr("xl/workbook.xml", XML + f'<workbook xmlns="{MAIN}" xmlns:r="{RELATIONS}"><sheets>' + "".join(f'<sheet name="{escape(name[:31], {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>' for i, (name, _, _) in zip(count, sheets)) + "</sheets></workbook>")
        book.writestr("xl/styles.xml", XML + f'<styleSheet xmlns="{MAIN}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="4"><xf xfId="0"/><xf numFmtId="4" xfId="0" applyNumberFormat="1"/><xf fontId="1" xfId="0" applyFont="1"/><xf numFmtId="14" xfId="0" applyNumberFormat="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
        for i, (_, header, rows) in zip(count, sheets):
            with book.open(f"xl/worksheets/sheet{i}.xml", "w") as f:
                columns = "".join(f'<col min="{n}" max="{n}" width="{max(12, min(len(h) + 3, 40))}" customWidth="1"/>' for n, h in enumerate(header, 1))
                f.write((XML + f'<worksheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>{columns}</cols><sheetData><row>').encode())
                f.write("".join(cell(h, 2) for h in header).encode() + b"</row>")
                for row in rows:
                    f.write(("<row>" + "".join(map(cell, row)) + "</row>").encode())
                f.write(b"</sheetData></worksheet>")
    return out.getvalue()

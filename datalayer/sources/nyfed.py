"""Federal Reserve Bank of New York, Global Supply Chain Pressure Index (GSCPI). No key.

request.url  the GSCPI data file. The New York Fed serves it at
             .../gscpi/downloads/gscpi_data.xlsx, but the bytes are a legacy Excel
             97-2003 workbook (OLE2, read with xlrd) despite the .xlsx name; ext()
             stores it under the extension its bytes have.

parse() reads every sheet: a row whose first cell is a date (text such as
"31-Jan-1998", or an Excel date) and whose second cell is a number is one monthly
observation, period "YYYY-MM", value = the index (standard deviations from its
average). Header and blank rows are skipped. parse() fails loudly if it
finds no observations (layout or date format changed) or the same month twice (a second
data sheet), rather than returning an empty or doubled series. The first sheet seen in a live probe
(2026-12-16) is "GSCPI Monthly Data", columns Date, GSCPI, 1998-01 onwards.

The New York Fed re-estimates the whole index each month, so history revises: a
pinned vintage is one estimate, and backtests on it are not real-time.
The file carries no release date the fetcher reads: the vintage is the retrieval date.
"""
from __future__ import annotations

import datetime as dt
import io

from . import Request

EXT = "xls"
OLE2 = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def build(series) -> Request:
    return Request("GET", series.request["url"])


def ext(content: bytes) -> str:
    if content.startswith(b"PK"):
        return "xlsx"
    if content.startswith(OLE2):
        return "xls"
    raise ValueError("GSCPI payload is neither an .xlsx nor an .xls workbook "
                     f"(starts {content[:16]!r})")


def period(cell) -> str | None:
    if isinstance(cell, (dt.date, dt.datetime)):
        return f"{cell.year:04d}-{cell.month:02d}"
    if isinstance(cell, str):
        for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%m/%d/%Y"):
            try:
                d = dt.datetime.strptime(cell.strip(), fmt)
                return f"{d.year:04d}-{d.month:02d}"
            except ValueError:
                continue
    return None


def sheets(content: bytes) -> dict[str, list[tuple]]:
    if content.startswith(b"PK"):
        import openpyxl

        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        return {ws.title: [tuple(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    import xlrd

    wb = xlrd.open_workbook(file_contents=content)
    out = {}
    for sh in wb.sheets():
        rows = []
        for i in range(sh.nrows):
            row = []
            for j in range(sh.ncols):
                v = sh.cell_value(i, j)
                if sh.cell_type(i, j) == xlrd.XL_CELL_DATE:
                    v = xlrd.xldate.xldate_as_datetime(v, wb.datemode)
                row.append(v)
            rows.append(tuple(row))
        out[sh.name] = rows
    return out


def parse(content: bytes) -> list[dict]:
    out = []
    for name, rows in sheets(content).items():
        for row in rows:
            if len(row) < 2:
                continue
            p = period(row[0])
            v = row[1]
            if p and isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append({"period": p, "value": float(v), "sheet": name})
    if not out:
        raise ValueError("no GSCPI observations found: the file layout or date format changed")
    seen = [r["period"] for r in out]
    dup = sorted({x for x in seen if seen.count(x) > 1})
    if dup:
        raise ValueError(f"GSCPI file has duplicate periods (more than one data sheet?): {dup[:5]}")
    return out


def source_vintage(content: bytes):
    return None  # no release date in the file; the vintage is the retrieval date

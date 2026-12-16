"""Offline tests for the New York Fed GSCPI source module."""
import io

import openpyxl

from datalayer import registry, sources


def series(request):
    return registry.Series(id="T", source="nyfed", description="d", units="u", transform="none",
                           frequency="M", request=request, vintage="", sha256="", verified=False)


def test_request_is_the_file_url():
    url = "https://www.newyorkfed.org/medialibrary/research/interactives/gscpi/downloads/gscpi_data.xlsx"
    req = sources.module("nyfed").build(series({"url": url}))
    assert req.method == "GET" and req.url == url


def test_ext_follows_the_bytes_not_the_name():
    mod = sources.module("nyfed")
    assert mod.ext(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1rest") == "xls"
    assert mod.ext(b"PK\x03\x04rest") == "xlsx"


def test_period_reads_text_and_date_cells():
    import datetime as dt
    p = sources.module("nyfed").period
    assert p("31-Jan-1998") == "1998-01"
    assert p(dt.datetime(2026, 11, 30)) == "2026-11"
    assert p("Date") is None and p("") is None and p(None) is None


def test_parse_skips_header_and_blank_rows():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "GSCPI Monthly Data"
    for row in (["Date", "GSCPI"], ["", ""], ["31-Jan-1998", -1.25], ["28-Feb-1998", 0.5],
                ["note", 3.0]):
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    rows = sources.module("nyfed").parse(buf.getvalue())
    assert [(r["period"], r["value"]) for r in rows] == [("1998-01", -1.25), ("1998-02", 0.5)]
    assert rows[0]["sheet"] == "GSCPI Monthly Data"
    assert sources.module("nyfed").source_vintage(buf.getvalue()) is None


class FakeSheet:
    """Stands in for an xlrd sheet: cells are (ctype, value)."""
    name = "GSCPI Monthly Data"

    def __init__(self, cells):
        self.cells = cells
        self.nrows, self.ncols = len(cells), 2

    def cell_type(self, i, j):
        return self.cells[i][j][0]

    def cell_value(self, i, j):
        return self.cells[i][j][1]


def test_xls_branch_reads_text_dates_excel_dates_and_skips_blanks(monkeypatch):
    import xlrd

    mod = sources.module("nyfed")
    text, empty, number, date = (xlrd.XL_CELL_TEXT, xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_NUMBER,
                                 xlrd.XL_CELL_DATE)
    serial_2026_11_30 = 46356.0  # Excel 1900 date system
    sheet = FakeSheet([[(text, "Date"), (text, "GSCPI")], [(empty, ""), (empty, "")],
                       [(text, "31-Jan-1998"), (number, -1.25)],
                       [(date, serial_2026_11_30), (number, 1.5)]])

    class FakeBook:
        datemode = 0

        def sheets(self):
            return [sheet]

    monkeypatch.setattr(xlrd, "open_workbook", lambda file_contents: FakeBook())
    rows = mod.parse(mod.OLE2 + b"rest")
    assert [(r["period"], r["value"]) for r in rows] == [("1998-01", -1.25), ("2026-11", 1.5)]


def test_parse_fails_loudly_on_no_rows_or_duplicate_months():
    import pytest

    mod = sources.module("nyfed")
    for data in ([["Date", "GSCPI"]], [["31-Jan-1998", 1.0]]):
        wb = openpyxl.Workbook()
        wb.active.title = "A"
        for r in data:
            wb.active.append(r)
        if len(data) == 1 and data[0][0] != "Date":
            ws2 = wb.create_sheet("B")
            ws2.append(["31-Jan-1998", 2.0])
        buf = io.BytesIO()
        wb.save(buf)
        with pytest.raises(ValueError):
            mod.parse(buf.getvalue())


def test_ext_refuses_a_page_that_is_not_a_workbook():
    import pytest

    with pytest.raises(ValueError):
        sources.module("nyfed").ext(b"<!DOCTYPE html>")

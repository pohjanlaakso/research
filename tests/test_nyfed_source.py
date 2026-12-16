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

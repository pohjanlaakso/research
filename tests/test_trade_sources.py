"""Offline tests for the Tulli (Uljas) and CPB source modules and the multi-step fetch."""
import io
import json

import pytest

from datalayer import fetch, registry, sources


def series(source, request):
    return registry.Series(id="T", source=source, description="d", units="u", transform="none",
                           frequency="M", request=request, vintage="", sha256="", verified=False)


# ---------------------------------------------------------------- Tulli

def test_tulli_data_request_joins_codes_with_double_quote():
    s = series("tulli", {"atype": "data", "ifile": "/DATABASE/X",
                         "classifiers": {"Flow": ["1", "2"], "Time period": "=ALL"}})
    req = sources.module("tulli").build(s)
    assert req.url == "https://uljas.tulli.fi/uljas/graph/api.aspx"
    assert req.params["konv"] == "json-stat" and req.params["Flow"] == '1"2'
    assert req.params["Time period"] == "=ALL" and req.params["ifile"] == "/DATABASE/X"


def test_tulli_metadata_has_no_observations():
    mod = sources.module("tulli")
    assert mod.parse(json.dumps({"dimension": [{"id": "D1"}]}).encode()) == []
    rows = mod.parse(json.dumps([{"ifile": "/DATABASE/X", "title": "CN"}]).encode())
    assert rows[0]["period"] is None


def test_tulli_jsonstat1_bundle_finds_time_by_its_codes():
    ds = {"dataset": {"updated": "2026-11-25", "value": [1.0, 2.0, 3.0, 4.0],
                      "dimension": {"id": ["D1", "D2"], "size": [2, 2],
                                    "D1": {"label": "Flow", "category": {"index": {"1": 0, "2": 1}}},
                                    "D2": {"label": "Time period",
                                           "category": {"index": {"202608": 0, "202609": 1}}}}}}
    raw = json.dumps(ds).encode()
    rows = sources.module("tulli").parse(raw)
    assert [(r["period"], r["D1"], r["value"]) for r in rows] == [
        ("202608", "1", 1.0), ("202609", "1", 2.0), ("202608", "2", 3.0), ("202609", "2", 4.0)]
    assert sources.module("tulli").source_vintage(raw) == "2026-11-25"


# ---------------------------------------------------------------- CPB

def xlsx(rows):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "trade_out"
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_cpb_parse_reads_labelled_rows_under_month_headers():
    content = xlsx([["CPB World Trade Monitor"], [None, None, "2026m01", "2026m02"],
                    ["World trade", "volume", 101.5, 102.0], ["", None, None, None]])
    rows = sources.module("cpb").parse(content)
    assert [(r["period"], r["value"], r["label"], r["sheet"]) for r in rows] == [
        ("2026-01", 101.5, "World trade | volume", "trade_out"),
        ("2026-02", 102.0, "World trade | volume", "trade_out")]
    assert sources.module("cpb").parse(b"<html></html>") == []


def test_cpb_follows_hops_then_spreadsheet_link():
    mod = sources.module("cpb")
    s = series("cpb", {"page": "https://www.cpb.nl/en", "hops": ["trade-?monitor"]})
    home = b'<a href="/en/about">a</a><a href="/en/world-trade-monitor-september-2026">w</a>'
    nxt = mod.follow(s, home, "https://www.cpb.nl/en", 0)
    assert nxt.url == "https://www.cpb.nl/en/world-trade-monitor-september-2026"
    page = b'<a href="/sites/default/files/cpb-wtm-202609.xlsx">data</a>'
    nxt = mod.follow(s, page, nxt.url, 1)
    assert nxt.url == "https://www.cpb.nl/sites/default/files/cpb-wtm-202609.xlsx"
    assert mod.follow(s, b"PK\x03\x04rest", nxt.url, 2) is None
    with pytest.raises(ValueError, match="candidate links"):
        mod.follow(s, b"<a href='/x'>x</a>", "https://www.cpb.nl/en", 1)


def test_fetch_one_follows_links_and_stores_the_spreadsheet(tmp_path, monkeypatch):
    content = xlsx([[None, "2026m01"], ["World trade", 100.0]])

    class Resp:
        def __init__(self, url, body):
            self.url, self.content, self.status_code = url, body, 200
            self.text = body.decode("latin-1")

    pages = {"https://www.cpb.nl/en": b'<a href="/en/world-trade-monitor">w</a>',
             "https://www.cpb.nl/en/world-trade-monitor": b'<a href="/f/wtm.xlsx">x</a>',
             "https://www.cpb.nl/f/wtm.xlsx": content}
    monkeypatch.setattr(fetch, "send", lambda req: Resp(req.url, pages[req.url]))
    s = series("cpb", {"page": "https://www.cpb.nl/en", "hops": ["trade-?monitor"]})
    r = fetch.fetch_one(s, dest_root=tmp_path, log=False)
    assert r["status"] == "OK" and r["url"] == "https://www.cpb.nl/f/wtm.xlsx" and r["n_obs"] == 1
    stored = list((tmp_path / "data" / "incoming" / "cpb" / "T").glob("*.xlsx"))
    assert len(stored) == 1 and stored[0].read_bytes() == content


# ---------------------------------------------------------------- UNIDO

def test_unido_monthly_request_lists_every_monthly_period_from_metadata():
    mod = sources.module("unido")
    s = series("unido", {"monthly": {"dataset": "IIP", "countryCode": "246", "variableCode": "53",
                                     "activityCodes": ["C"]}})
    first = mod.build(s)
    assert first.method == "GET" and first.url.endswith("/portal/dataset/getDataset/IIP")
    meta = json.dumps({"id": 179, "periods": ["2019", "2020 M01", "2020 M02", "2020 Q1"]}).encode()
    nxt = mod.follow(s, meta, first.url, 0)
    assert nxt.method == "POST" and nxt.url.endswith("/portal/dataset/getData")
    assert nxt.json["periods"] == ["2020 M01", "2020 M02"] and nxt.json["datasetId"] == 179
    assert nxt.json["variableCode"] == "53" and nxt.json["activityCodes"] == ["C"]
    assert mod.follow(s, b'{"data": []}', nxt.url, 1) is None
    with pytest.raises(ValueError, match="no monthly periods"):
        mod.follow(s, b'{"id": 1, "periods": ["2019"]}', first.url, 0)


def test_unido_parse_reads_p_a_v_records():
    raw = json.dumps({"data": [{"p": "2020 M01", "a": "C", "v": 100.5},
                               {"p": "2020 M02", "a": "C", "v": None}]}).encode()
    rows = sources.module("unido").parse(raw)
    assert rows == [{"period": "2020 M01", "value": 100.5, "a": "C"}]
    assert sources.module("unido").parse(b"<html>challenge</html>") == []

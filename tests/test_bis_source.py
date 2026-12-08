"""Offline tests for the BIS source module (SDMX-CSV EER data and the weight workbooks)."""
import io

import pytest

from datalayer import registry, sources


def series(request):
    return registry.Series(id="T", source="bis", description="d", units="u", transform="none",
                           frequency="M", request=request, vintage="", sha256="", verified=False)


def test_bis_sdmx_request_uses_v1_csv():
    req = sources.module("bis").build(series({"flow": "WS_EER", "key": "M.N+R.B.FI"}))
    assert req.url == "https://stats.bis.org/api/v1/data/WS_EER/M.N+R.B.FI/all"
    assert req.params == {"format": "csv"}


def test_bis_csv_parse_keeps_dimensions():
    raw = (b"FREQ,EER_TYPE,EER_BASKET,REF_AREA,UNIT_MEASURE,TIME_PERIOD,OBS_VALUE\n"
           b"M,N,B,FI,882,2026-09,101.5\nM,R,B,FI,882,2026-09,\n")
    mod = sources.module("bis")
    rows = mod.parse(raw)
    assert rows == [{"period": "2026-09", "value": 101.5, "FREQ": "M", "EER_TYPE": "N",
                     "EER_BASKET": "B", "REF_AREA": "FI", "UNIT_MEASURE": "882"}]
    assert mod.ext(raw) == "csv"


def weights_xlsx():
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "2020_2022"
    for r in [["BIS effective exchange rates"], ["Weighting matrix"], ["in per cent"], [],
              [None, None, "Weight on:"], ["In the EER for:", None, "FI", "SE", "Total"],
              ["Finland", "FI", None, 12.5, 100], ["Sweden", "SE", 3.25, None, 100], [],
              ["Note: The euro area (XM) is treated as a single entity."]]:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_bis_weights_parse_one_row_per_cell_without_total():
    raw = weights_xlsx()
    mod = sources.module("bis")
    rows = mod.parse(raw)
    assert [(r["period"], r["eer_for"], r["weight_on"], r["value"]) for r in rows] == [
        ("2020_2022", "FI", "SE", 12.5), ("2020_2022", "SE", "FI", 3.25)]
    assert mod.ext(raw) == "xlsx"
    req = mod.build(series({"kind": "weights", "url": "https://www.bis.org/x.xlsx"}))
    assert req.url == "https://www.bis.org/x.xlsx" and req.params == {}

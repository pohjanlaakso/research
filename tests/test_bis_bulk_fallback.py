"""quarterly/download.py takes BIS exchange rates from the bulk file when the data service
fails. The bulk layout below was copied from the file published on 2026-12-22."""
from __future__ import annotations

import importlib.util
import io
import json
import types
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bis_bulk_download", ROOT / "quarterly" / "download.py")
DL = importlib.util.module_from_spec(spec)
spec.loader.exec_module(DL)

HEADER = ("STRUCTURE,STRUCTURE_ID,ACTION,FREQ:Frequency,EER_TYPE:Type,EER_BASKET:Basket,REF_AREA:Reference area,"
          "TIME_PERIOD:Time period or range,OBS_VALUE:Observation Value,TIME_FORMAT:Time Format,"
          "COLLECTION:Collection Indicator,TITLE_TS:Title (tseries level),UNIT_MEASURE:Unit of measure,"
          "OBS_STATUS:Observation Status,OBS_CONF:Observation confidentiality,OBS_PRE_BREAK:Pre-Break Observation")
LABEL = {"M": "M: Monthly", "D": "D: Daily", "N": "N: Nominal", "R": "R: Real", "FI": "FI: Finland",
         "CN": "CN: China", "SE": "SE: Sweden"}
BASKET = {"B": "B: Broad (64 economies)", "N": "N: Narrow (27 economies)"}


def row(freq, kind, basket, area, period, value):
    return (f"dataflow,BIS:WS_EER(1.0): Effective exchange rates,I,{LABEL.get(freq, '')},{LABEL[kind]},{BASKET[basket]},"
            f'{LABEL[area]},{period},{value},,A: Average,"Title, with a comma",,A: Normal value,F: Free,')


ROWS = [row("", "N", "B", "FI", "", ""),                       # describes a series: no period
        row("M", "R", "B", "FI", "", "5"),
        row("M", "R", "B", "FI", "2026-10", "101.25"), row("M", "R", "B", "FI", "2026-11", "NaN"),
        row("M", "N", "B", "FI", "2026-10", "110.5"), row("D", "N", "B", "FI", "2026-10-01", "999"),
        row("M", "N", "N", "SE", "2026-10", "888"), row("M", "N", "B", "CN", "2026-10", "120.75")]


def bulk(rows=ROWS, header=HEADER) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("WS_EER_csv_flat.csv", "\n".join([header, *rows]) + "\n")
    return out.getvalue()


@pytest.fixture
def network(monkeypatch):
    """http() with the data service answering `service` (an exception is raised) and the
    bulk address `bulk`; `calls` lists the addresses asked for."""
    net = types.SimpleNamespace(service=RuntimeError("HTTP 503"), bulk=bulk(), calls=[])

    def http(method, url, **kw):
        net.calls.append(url)
        body = net.bulk if url == DL.BIS_BULK else net.service
        if isinstance(body, Exception):
            raise body
        return types.SimpleNamespace(content=body, url=url, status_code=200)
    monkeypatch.setattr(DL, "http", http)
    DL._bis_bulk_file.cache_clear()
    yield net
    DL._bis_bulk_file.cache_clear()


def request(key):
    return {"url": DL.BIS_EER + key + "/all", "params": {"format": "csv"}}


def values(content):
    return {(r["EER_TYPE"], r["EER_BASKET"], r["REF_AREA"], r["period"]): r["value"] for r in DL.parse_bis_csv(content)}


def test_only_the_wanted_series_are_read_with_the_service_codes():
    got = values(DL.bis_bulk_extract(bulk(), "M.N+R.B.FI"))
    assert got == {("R", "B", "FI", "2026-10"): 101.25, ("N", "B", "FI", "2026-10"): 110.5}


def test_a_combination_bis_does_not_publish_is_left_out(capsys):
    got = values(DL.bis_bulk_extract(bulk(), "M.N.B+N.CN+SE"))
    assert got == {("N", "B", "CN", "2026-10"): 120.75, ("N", "N", "SE", "2026-10"): 888.0}
    assert "left out: M.N.B.SE, M.N.N.CN" in capsys.readouterr().out


@pytest.mark.parametrize("kw, key, message", [
    ({}, "M.N.B.FI+XM", "REF_AREA XM"),
    ({"rows": ROWS[:2]}, "M.N.B.FI", "FREQ M"),
    ({"header": HEADER.replace("OBS_VALUE:", "VALUE:")}, "M.N.B.FI", "OBS_VALUE")])
def test_a_changed_file_stops_the_run(kw, key, message):
    with pytest.raises((RuntimeError, ValueError), match=message):
        DL.bis_bulk_extract(bulk(**kw), key)


def test_a_working_service_is_used_unchanged(network):
    network.service = b"FREQ,EER_TYPE,EER_BASKET,REF_AREA,TIME_PERIOD,OBS_VALUE\nM,N,B,FI,2026-10,1\n"
    url, content, vintage = DL.fetch_bis_csv(request("M.N.B.FI"))
    assert (url, content, vintage) == (request("M.N.B.FI")["url"], network.service, None)
    assert DL.BIS_BULK not in network.calls


@pytest.mark.parametrize("answer", [RuntimeError("HTTP 503"), b"<html>Application is not available</html>",
                                    b"FREQ,TIME_PERIOD,OBS_VALUE\n"])
def test_bulk_file_replaces_a_failed_service_and_is_downloaded_once(network, tmp_path, capsys, answer):
    network.service = answer
    sources = {"FI": ("bis_csv", request("M.N+R.B.FI")), "CN": ("bis_csv", request("M.N.B.CN"))}
    DL.download_all(sources, tmp_path)
    raw, manifest = DL.read_downloads(sources, tmp_path)
    assert len(raw["FI"]) == 2 and list(raw["CN"]["value"]) == [120.75]
    assert {m["url"] for m in manifest.values()} == {DL.BIS_BULK}
    assert network.calls.count(DL.BIS_BULK) == 1
    assert "Using the BIS bulk file instead" in capsys.readouterr().out
    assert json.loads((tmp_path / "manifest.json").read_text())["FI"]["file"] == "FI.csv"


def test_both_failing_names_both_and_prepares_nothing(network, tmp_path):
    network.bulk = RuntimeError("HTTP 404")
    with pytest.raises(SystemExit, match="data service: HTTP 503; BIS bulk file: RuntimeError: HTTP 404"):
        DL.download_all({"FI": ("bis_csv", request("M.N.B.FI"))}, tmp_path)
    assert not (tmp_path / "manifest.json").exists()

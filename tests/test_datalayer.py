"""Tests for datalayer/, on synthetic payloads only.

Fixture values are made up to exercise parsing; they are not data. No test
touches the network: `send` is replaced, and load() must work with it disabled.
"""
import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from datalayer import fetch, load, registry, results, sources, transforms  # noqa: E402
from datalayer.load import NotPinned  # noqa: E402
from datalayer.store import sha256_bytes  # noqa: E402
import claim_linter as cl  # noqa: E402

JSONSTAT = json.dumps({
    "version": "2.0", "class": "dataset", "updated": "2026-11-20T23:00:00+0100",
    "id": ["freq", "geo", "time"], "size": [1, 1, 3],
    "dimension": {
        "freq": {"category": {"index": {"A": 0}}},
        "geo": {"category": {"index": {"XX": 0}}},
        "time": {"category": {"index": {"2001": 0, "2002": 1, "2003": 2}}},
    },
    "value": {"0": 100.0, "1": 110.0, "2": 121.0},
    "status": {"2": "p"},
}).encode()

SDMXCSV = (b"DATAFLOW,REF_AREA,FREQ,TIME_PERIOD,OBS_VALUE\n"
           b"X:Y(1.0),XX,Q,2001-Q1,5\nX:Y(1.0),XX,Q,2001-Q2,\nX:Y(1.0),XX,Q,2001-Q3,7.5\n")
COMTRADE = json.dumps({"data": [{"period": "2001", "reporterCode": 999, "partnerCode": 0,
                                 "flowCode": "X", "cmdCode": "TOTAL", "primaryValue": 42.0}]}).encode()
WTO = json.dumps({"Dataset": [{"IndicatorCode": "T", "ReportingEconomyCode": "999",
                               "Year": 2001, "PeriodCode": "A", "Value": 3.0}]}).encode()


def series(source="eurostat", **kw):
    base = dict(id="TEST_SERIES", source=source, description="synthetic", units="units",
                transform="none", frequency="A", request={"dataset": "d", "filters": {}},
                vintage="", sha256="", verified=False)
    base.update(kw)
    return registry.Series(**base)


# ---------------------------------------------------------------- registry

def test_repo_registry_is_valid():
    reg = registry.load_registry()
    assert reg, "data/series.toml lists no series"
    assert {s.source for s in reg.values()} == set(registry.SOURCES), "one series per source at least"


def test_registry_rejects_half_pinned(tmp_path):
    p = tmp_path / "s.toml"
    p.write_text('[series.X]\nsource="eurostat"\ndescription="d"\nunits="u"\ntransform="none"\n'
                 'frequency="A"\nrequest={}\nvintage="2026-01-01"\nsha256=""\nverified=false\n')
    with pytest.raises(registry.RegistryError, match="pinned together"):
        registry.load_registry(p)


def test_every_pinned_series_loads_from_raw(monkeypatch):
    """A pinned vintage must exist in data/raw/ with the pinned checksum, offline."""
    monkeypatch.setattr(fetch, "send", lambda *a, **k: pytest.fail("load() used the network"))
    for s in registry.load_registry().values():
        # licensed series (source "restricted") live in the private research-sources repo and
        # are read in sessions only, never in this public repo's CI (docs/data-layer.md)
        if s.pinned and s.source != "restricted":
            df = load(s.id)
            assert df.attrs["vintage"] == s.vintage and len(df) > 0


def test_unpinned_series_is_unavailable():
    unpinned = [s for s in registry.load_registry().values() if not s.pinned]
    if unpinned:
        with pytest.raises(NotPinned, match="data unavailable"):
            load(unpinned[0].id)


# ---------------------------------------------------------------- parsers

def test_jsonstat_parse_and_vintage():
    mod = sources.module("eurostat")
    rows = mod.parse(JSONSTAT)
    assert [(r["period"], r["value"]) for r in rows] == [("2001", 100.0), ("2002", 110.0), ("2003", 121.0)]
    assert rows[2]["status"] == "p" and rows[0]["geo"] == "XX"
    assert mod.source_vintage(JSONSTAT) == "2026-11-20"


def test_sdmx_csv_skips_missing():
    rows = sources.module("oecd").parse(SDMXCSV)
    assert [(r["period"], r["value"]) for r in rows] == [("2001-Q1", 5.0), ("2001-Q3", 7.5)]
    assert sources.module("oecd").parse(b"<?xml version='1.0'?><x/>") == []


def test_comtrade_and_wto_parse():
    assert sources.module("comtrade").parse(COMTRADE)[0]["value"] == 42.0
    assert sources.module("wto").parse(WTO)[0]["period"] == "2001"


def test_statfin_listing_probe():
    rows = sources.module("statfin").parse(json.dumps([{"id": "tul", "text": "Trade"}]).encode())
    assert rows[0]["id"] == "tul" and rows[0]["period"] is None


# ---------------------------------------------------------------- requests

def test_all_registered_requests_build():
    for s in registry.load_registry().values():
        req = sources.module(s.source).build(s)
        assert req.url.startswith("https://")


def test_keys_come_from_env_and_are_redacted(monkeypatch):
    s = series("comtrade", request={"type": "C", "freq": "A", "classification": "HS", "params": {}})
    monkeypatch.delenv("COMTRADE_API_KEY", raising=False)
    assert "/public/v1/preview/" in sources.module("comtrade").build(s).url
    monkeypatch.setenv("COMTRADE_API_KEY", "secret-value")
    req = sources.module("comtrade").build(s)
    assert "/data/v1/get/" in req.url and req.headers["Ocp-Apim-Subscription-Key"] == "secret-value"
    assert "secret" not in fetch.redact(req.url, {"subscription-key": "secret-value"})
    monkeypatch.delenv("COMTRADE_API_KEY")
    multi = series("comtrade", request={"type": "C", "freq": "A", "classification": "HS",
                                        "params": {"period": "2001,2002"}})
    assert sources.module("comtrade").build(multi).key_required  # preview takes one period


# ---------------------------------------------------------------- fetch

class FakeResp:
    def __init__(self, status, content):
        self.status_code, self.content, self.text = status, content, content.decode("utf-8", "replace")


def test_fetch_writes_incoming_and_log_then_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "send", lambda req: FakeResp(200, JSONSTAT))
    s = series()
    r = fetch.fetch_one(s, dest_root=tmp_path)
    assert r["status"] == "OK" and r["vintage"] == "2026-11-20" and r["vintage_kind"] == "source"
    files = list((tmp_path / "data/incoming/eurostat/TEST_SERIES").glob("*.json"))
    payload = [f for f in files if not f.name.endswith(".meta.json")]
    assert len(payload) == 1 and payload[0].name.startswith("2026-11-20__")
    meta = json.loads(Path(str(payload[0]) + ".meta.json").read_text())
    assert meta["sha256"] == sha256_bytes(JSONSTAT) and meta["units"] == "units"
    log = list(csv.DictReader((tmp_path / "data/incoming/FETCH_LOG.csv").open()))
    assert log[0]["series_id"] == "TEST_SERIES" and log[0]["note"] == "series not verified"
    assert fetch.fetch_one(s, dest_root=tmp_path)["status"] == "UNCHANGED"


def test_fetch_failure_is_reported_not_hidden(tmp_path, monkeypatch):
    def boom(req):
        raise ConnectionError("proxy refused")
    monkeypatch.setattr(fetch, "send", boom)
    r = fetch.fetch_one(series(), dest_root=tmp_path)
    assert r["status"] == "FAILED" and "proxy refused" in r["detail"]
    assert not (tmp_path / "data").exists()

    monkeypatch.setattr(fetch, "send", lambda req: FakeResp(404, b"no such dataset"))
    assert fetch.fetch_one(series(), dest_root=tmp_path)["status"] == "FAILED"


def test_wto_without_key_is_skipped(tmp_path, monkeypatch):
    monkeypatch.delenv("WTO_API_KEY", raising=False)
    monkeypatch.setattr(fetch, "send", lambda req: pytest.fail("sent without key"))
    s = series("wto", request={"endpoint": "data", "params": {}})
    assert fetch.fetch_one(s, dest_root=tmp_path)["status"] == "SKIPPED"


# ---------------------------------------------------------------- pinned load, transforms, results

@pytest.fixture
def pinned_repo(tmp_path):
    raw = tmp_path / "data/raw/eurostat/TEST_SERIES"
    raw.mkdir(parents=True)
    (raw / "2026-11-20.json").write_bytes(JSONSTAT)
    reg = tmp_path / "series.toml"
    reg.write_text(
        '[series.TEST_SERIES]\nsource="eurostat"\ndescription="synthetic"\nunits="EUR million"\n'
        'transform="none"\nfrequency="A"\nrequest={dataset="d", filters={}}\n'
        f'vintage="2026-11-20"\nsha256="{sha256_bytes(JSONSTAT)}"\nverified=true\n')
    (tmp_path / "analysis").mkdir()
    (tmp_path / "analysis/make.py").write_text("# synthetic producer\n")
    (tmp_path / "results").mkdir()
    return tmp_path, reg


def test_load_checks_checksum(pinned_repo):
    root, reg = pinned_repo
    df = load("TEST_SERIES", root=root, registry=reg)
    assert list(df["value"]) == [100.0, 110.0, 121.0]
    assert df.attrs["units"] == "EUR million" and df.attrs["path"].startswith("data/raw/")
    (root / "data/raw/eurostat/TEST_SERIES/2026-11-20.json").write_bytes(JSONSTAT + b" ")
    with pytest.raises(registry.RegistryError, match="sha256"):
        load("TEST_SERIES", root=root, registry=reg)


def test_transforms(pinned_repo):
    root, reg = pinned_repo
    df = load("TEST_SERIES", root=root, registry=reg)
    assert transforms.apply("level", df, "2003", "A") == 121.0
    assert transforms.apply("yoy_pct", df, "2003", "A") == pytest.approx(10.0)
    assert transforms.apply("diff", df, "2002", "A") == 10.0
    with pytest.raises(KeyError):
        transforms.apply("yoy_pct", df, "2001", "A")


def test_record_writes_linter_valid_result(pinned_repo, monkeypatch):
    root, reg = pinned_repo
    out = root / "results/results.json"
    results.record("x_growth", 10.0, series_id="TEST_SERIES", transform="yoy_pct", period="2003",
                   produced_by="analysis/make.py", units="percent", path=out, root=root, registry=reg)
    entry = json.loads(out.read_text())["results"]["x_growth"]
    assert entry["vintage"] == "2026-11-20" and entry["kind"] == "observed"
    monkeypatch.setattr(cl, "REPO_ROOT", root)
    assert cl.load_results(out)["x_growth"]["value"] == 10.0


def test_record_refuses_unpinned(tmp_path):
    # a registry of its own: the repo's series may all be pinned
    reg = tmp_path / "s.toml"
    reg.write_text('[series.U]\nsource="eurostat"\ndescription="d"\nunits="u"\ntransform="none"\n'
                   'frequency="A"\nrequest={}\nvintage=""\nsha256=""\nverified=false\n')
    with pytest.raises(ValueError, match="not pinned"):
        results.record("r", 1.0, series_id="U", transform="level", period="2001",
                       produced_by="datalayer/results.py", path=tmp_path / "r.json", registry=reg)


def test_promote_pin_edits_only_that_series(tmp_path):
    spec = importlib.util.spec_from_file_location("promote", ROOT / "scripts/promote_incoming.py")
    promote = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(promote)
    reg = tmp_path / "s.toml"
    block = ('source="eurostat"\ndescription="d"\nunits="u"\ntransform="none"\nfrequency="A"\n'
             'request={}\nvintage = ""\nsha256 = ""\nverified=false\n')
    reg.write_text(f"[series.A]\n{block}\n[series.B]\n{block}")
    promote.pin("B", "2026-11-20", "a" * 64, reg)
    r = registry.load_registry(reg)
    assert r["B"].vintage == "2026-11-20" and r["B"].sha256 == "a" * 64
    assert not r["A"].pinned


SDMX_ML_SS = b"""<?xml version="1.0"?>
<message:StructureSpecificData xmlns:message="urn:m"><message:DataSet>
<Series COUNTRY="XX" INDICATOR="I" FREQUENCY="A"><Obs TIME_PERIOD="2001" OBS_VALUE="1.5"/>
<Obs TIME_PERIOD="2002" OBS_VALUE="NaN"/></Series></message:DataSet></message:StructureSpecificData>"""
SDMX_ML_GENERIC = b"""<?xml version="1.0"?>
<m:GenericData xmlns:m="urn:m" xmlns:g="urn:g"><m:DataSet><g:Series>
<g:SeriesKey><g:Value id="REF_AREA" value="XX"/></g:SeriesKey>
<g:Obs><g:ObsDimension value="2001"/><g:ObsValue value="2.5"/></g:Obs></g:Series></m:DataSet></m:GenericData>"""


def test_sdmx_ml_data_is_parsed():
    imf = sources.module("imf")
    rows = imf.parse(SDMX_ML_SS)
    assert rows == [{"period": "2001", "value": 1.5, "COUNTRY": "XX", "INDICATOR": "I", "FREQUENCY": "A"}]
    rows = imf.parse(SDMX_ML_GENERIC)
    assert rows[0]["period"] == "2001" and rows[0]["value"] == 2.5 and rows[0]["REF_AREA"] == "XX"
    assert imf.parse(b"<?xml version='1.0'?><Structure><Dataflow id='X'/></Structure>") == []


def test_statfin_metadata_mode_is_a_get():
    s = series("statfin", request={"path": "tpulk/x.px", "mode": "metadata"})
    req = sources.module("statfin").build(s)
    assert req.method == "GET" and req.url.endswith("tpulk/x.px")
    meta = json.dumps({"title": "t", "variables": [{"code": "V", "values": ["a"]}]}).encode()
    assert sources.module("statfin").parse(meta) == []


def test_promote_latest_per_series_and_verified(tmp_path):
    spec = importlib.util.spec_from_file_location("promote2", ROOT / "scripts/promote_incoming.py")
    promote = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(promote)
    d = tmp_path / "data/incoming/eurostat/A"
    d.mkdir(parents=True)
    for name in ("2026-01-01__20260102T000000Z.json", "2026-02-01__20260202T000000Z.json"):
        (d / name).write_text("{}")
        (d / (name + ".meta.json")).write_text("{}")
    assert [p.name for p in promote.latest_incoming(tmp_path)] == ["2026-02-01__20260202T000000Z.json"]
    reg = tmp_path / "s.toml"
    reg.write_text('[series.A]\nsource="eurostat"\ndescription="d"\nunits="u"\ntransform="none"\n'
                   'frequency="A"\nrequest={}\nvintage = ""\nsha256 = ""\nverified = false\n')
    promote.pin("A", "2026-02-01", "b" * 64, reg, verified=True)
    assert registry.load_registry(reg)["A"].verified is True


def test_load_finds_payload_stored_with_other_extension(pinned_repo):
    root, reg = pinned_repo
    raw = root / "data/raw/eurostat/TEST_SERIES"
    (raw / "2026-11-20.json").rename(raw / "2026-11-20.xmlish")
    assert len(load("TEST_SERIES", root=root, registry=reg)) == 3

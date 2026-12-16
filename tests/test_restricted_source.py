"""Offline tests for licensed (restricted) series: parse, storage path, fetch skip, pull."""
import datetime as dt
import io
from pathlib import Path

import openpyxl
import pytest

from datalayer import fetch, registry, restricted, sources
from datalayer.store import sha256_bytes

ROOT = Path(__file__).resolve().parent.parent


def series(sha="", vintage="", path="data/macrobond/BDI/2026-12-16.xlsx"):
    return registry.Series(id="BDI_T", source="restricted", description="d", units="u",
                           transform="none", frequency="D",
                           request={"repo": "o/private", "path": path}, vintage=vintage,
                           sha256=sha, verified=False)


def workbook(rows) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


MACROBOND = [[None, None, None, None],
             [None, None, None, "World, Baltic Exchange, Shipping, Dry Index (BDI), USD"],
             [None, None, dt.datetime(1985, 1, 4), 1000],
             [None, None, dt.datetime(1985, 1, 7), 998.5]]


def test_parse_reads_dated_rows_and_skips_labels():
    rows = sources.module("restricted").parse(workbook(MACROBOND))
    assert [(r["period"], r["value"]) for r in rows] == [("1985-01-04", 1000.0), ("1985-01-07", 998.5)]


def test_parse_fails_on_no_rows_and_duplicate_dates():
    mod = sources.module("restricted")
    with pytest.raises(ValueError):
        mod.parse(workbook([["label", None]]))
    with pytest.raises(ValueError):
        mod.parse(workbook(MACROBOND + [[None, None, dt.datetime(1985, 1, 4), 5]]))


def test_request_reads_the_private_repo_with_a_required_token():
    req = sources.module("restricted").build(series())
    assert req.url == "https://api.github.com/repos/o/private/contents/data/macrobond/BDI/2026-12-16.xlsx"
    assert req.params == {"ref": "main"} and req.key_required


def test_restricted_files_live_outside_data_raw_and_are_git_ignored():
    assert series().raw_dir(ROOT) == ROOT / "data" / "restricted" / "BDI_T"
    assert "data/restricted/" in (ROOT / ".gitignore").read_text().splitlines()


def test_fetch_never_writes_a_restricted_series(tmp_path, monkeypatch):
    monkeypatch.setenv("RESEARCH_SOURCES_TOKEN", "t")     # get past the key check: the guard must hold
    monkeypatch.setattr(fetch, "send", lambda *a, **k: pytest.fail("fetch sent a request"))
    r = fetch.fetch_one(series(), dest_root=tmp_path)
    assert r["status"] == "SKIPPED"
    assert not (tmp_path / "data").exists()


class Resp:
    def __init__(self, content, status=200):
        self.content, self.status_code = content, status


def test_pull_keeps_only_a_file_matching_the_pin(tmp_path, monkeypatch):
    good = workbook(MACROBOND)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr(restricted, "token", lambda: "t")
    monkeypatch.setattr(fetch, "send", lambda req: Resp(good))
    s = series(sha=sha256_bytes(good), vintage="2026-12-16")
    assert restricted.pull(s, tmp_path).startswith("OK")
    assert (tmp_path / "data/restricted/BDI_T/2026-12-16.xlsx").read_bytes() == good
    bad = series(sha="0" * 64, vintage="2026-12-15")
    assert restricted.pull(bad, tmp_path).startswith("FAILED")
    assert not (tmp_path / "data/restricted/BDI_T/2026-12-15.xlsx").exists()


def test_pull_without_token_fails_and_keeps_nothing(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr(restricted, "token", lambda: None)
    assert restricted.pull(series(sha="0" * 64, vintage="2026-12-16"), tmp_path).startswith("FAILED")
    assert not (tmp_path / "data").exists()


def write_registry(tmp_path, sha, vintage="2026-12-16", path=None):
    path = path or f"data/macrobond/BDI/{vintage}.xlsx"
    reg = tmp_path / "series.toml"
    reg.write_text(f"""[series.BDI_T]
source = "restricted"
description = "d"
units = "u"
transform = "none"
frequency = "D"
request = {{ repo = "o/private", path = "{path}" }}
vintage = "{vintage}"
sha256 = "{sha}"
verified = false
""")
    return reg


def test_load_reads_a_restricted_file_and_checks_its_pin(tmp_path):
    from datalayer.load import load
    good = workbook(MACROBOND)
    d = tmp_path / "data" / "restricted" / "BDI_T"
    d.mkdir(parents=True)
    (d / "2026-12-16.xlsx").write_bytes(good)
    df = load("BDI_T", root=tmp_path, registry=write_registry(tmp_path, sha256_bytes(good)))
    assert list(df["value"]) == [1000.0, 998.5]
    with pytest.raises(registry.RegistryError):
        load("BDI_T", root=tmp_path, registry=write_registry(tmp_path, "0" * 64))


def test_only_the_pinned_vintage_of_a_restricted_series_loads(tmp_path):
    from datalayer.load import NotPinned, load_vintage
    reg = write_registry(tmp_path, "0" * 64)
    with pytest.raises(NotPinned):
        load_vintage("BDI_T", "1900-01-01", root=tmp_path, registry=reg)


def test_ext_of_refuses_non_xlsx_and_pull_reports_it(tmp_path, monkeypatch):
    s = series(sha="0" * 64, vintage="2026-12-16", path="data/x/2026-12-16.csv")
    with pytest.raises(ValueError):
        sources.module("restricted").ext_of(s)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert restricted.pull(s, tmp_path).startswith("FAILED")


def test_pull_refuses_to_run_in_github_actions(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr(restricted, "token", lambda: pytest.fail("token read in CI"))
    assert "sessions only" in restricted.pull(series(sha="0" * 64, vintage="2026-12-16"), tmp_path)


def test_pinned_restricted_paths_carry_their_vintage_and_are_xlsx():
    for s in registry.load_registry().values():
        if s.source == "restricted" and s.pinned:
            assert s.request["path"].endswith(f"/{s.vintage}.xlsx")
            assert sources.module("restricted").ext_of(s) == "xlsx"


def test_parse_takes_a_value_after_a_blank_cell_and_refuses_several_series():
    rows = sources.module("restricted").parse(workbook([[dt.datetime(1985, 1, 4), None, 7.0]]))
    assert [(r["period"], r["value"]) for r in rows] == [("1985-01-04", 7.0)]
    with pytest.raises(ValueError):
        sources.module("restricted").parse(workbook([[dt.datetime(1985, 1, 4), 1.0, 2.0]]))


def test_record_refuses_restricted_series(tmp_path):
    from datalayer import results
    reg = write_registry(tmp_path, "0" * 64)
    with pytest.raises(ValueError, match="restricted"):
        results.record("x", 1.0, series_id="BDI_T", transform="level", period="2026-12-15",
                       produced_by="datalayer/results.py", kind="model", path=tmp_path / "r.json",
                       registry=reg)

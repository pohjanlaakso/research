"""The quarterly forecast scripts (quarterly/) are standalone and reproduce the
model-competition forecasts at origin 2026Q3: B1-CPB-L2 and A2 (prices there are value
minus volume), exactly against the research code run on the same machine, and closely
against the recorded files (forecasts/competition/r3b_expanding.csv, r2_expanding.csv).

The scripts are copied to a folder outside the repository and run there on a downloads
folder built from the pinned files in data/raw/ (the same bytes the sources served), so
any import from the repository would fail."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "2026Q3"
NAMES = {"FI_EXP_VOL_SA": "export volume", "FI_IMP_VOL_SA": "import volume",
         "FI_EXP_PRICE_SA": "export price", "FI_IMP_PRICE_SA": "import price"}

sys.path.insert(0, str(ROOT / "quarterly"))
import step1_data as S1  # noqa: E402
import step2_bvar as S2  # noqa: E402


def pinned_downloads(folder: Path) -> Path:
    """A downloads folder (files + manifest.json, as step 1 writes it) holding the pinned
    vintages of data/raw/, with their pinned vintage dates."""
    from datalayer.load import raw_path
    from datalayer.registry import get
    folder.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for sid in S1.SOURCES:
        series = get(sid)
        src = raw_path(series)
        content = src.read_bytes()
        assert hashlib.sha256(content).hexdigest() == series.sha256, f"{sid}: not the pinned file"
        name = f"{sid}{src.suffix}"
        (folder / name).write_bytes(content)
        manifest[sid] = {"file": name, "vintage": series.vintage,
                         "sha256": hashlib.sha256(content).hexdigest()}
    (folder / "manifest.json").write_text(json.dumps(manifest))
    return folder


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    base = tmp_path_factory.mktemp("standalone")
    scripts = base / "quarterly_copy"
    shutil.copytree(ROOT / "quarterly", scripts, ignore=shutil.ignore_patterns("runs", "__pycache__"))
    downloads = pinned_downloads(base / "downloads")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "QUARTERLY_RUNS")}
    for args in (["step1_data.py", "--from-folder", str(downloads), "--origin", ORIGIN],
                 ["step2_bvar.py"], ["step3_dfm.py"]):
        r = subprocess.run([sys.executable, args[0], *args[1:]], cwd=scripts, env=env,
                           capture_output=True, text=True)
        assert r.returncode == 0, f"{args[0]} failed:\n{r.stdout[-2000:]}\n{r.stderr[-4000:]}"
    return scripts / "runs" / ORIGIN / "forecasts"


def test_scripts_import_nothing_from_the_repository():
    """Only the standard library, pip packages and the folder's own common.py."""
    own = {"common", "step1_data", "step2_bvar", "step3_dfm"}
    allowed = own | {"numpy", "pandas", "scipy", "statsmodels", "requests", "openpyxl", "matplotlib"}
    import ast
    for f in (ROOT / "quarterly").glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module.split(".")[0]]
            for n in names:
                assert n in allowed or n in sys.stdlib_module_names, f"{f.name} imports {n}"


# The research code, run here in a subprocess with the same numerical settings as the
# scripts (single-threaded OpenBLAS, Haswell kernel), gives the reference forecasts on
# this machine. The scripts must equal it to 1e-12. The recorded files were computed on
# another machine: on a different CPU the BVAR's optimiser and posterior medians move in
# the 4th-5th decimal of the log (a GitHub runner on 2026-12-22 gave 1.6e-4, and moved
# recorded round-1 figures the same way). They are checked with the recompute tolerance
# docs/forecast-methods.md sets for backtest results: relative 1e-3 on the levels.
RECORDED_RTOL = 1e-3
REFERENCE = """
import sys, pandas as pd
from forecasting.competition.data import full_data
from forecasting.competition import round3 as R3, round2 as R2
full = full_data(); T = pd.Period("2026Q3", freq="Q")
rows, _ = R3.origin_r3(full, T, "expanding", "B1-CPB-L2")
b = pd.DataFrame(rows, columns=R3.COLS)
a = R2.a2(full, T, None)
d = pd.DataFrame([(t, s + 1, v) for t, p in a.items() for s, v in enumerate(p)],
                 columns=["target", "step", "log_forecast"])
b.to_csv(sys.argv[1], index=False, float_format="%.17g")
d.to_csv(sys.argv[2], index=False, float_format="%.17g")
"""


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    out = tmp_path_factory.mktemp("reference")
    env = {**os.environ, "OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
           "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "PYTHONPATH": str(ROOT)}
    r = subprocess.run([sys.executable, "-c", REFERENCE, str(out / "bvar.csv"), str(out / "a2.csv")],
                       cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-4000:]
    return pd.read_csv(out / "bvar.csv"), pd.read_csv(out / "a2.csv")


def _recorded(file: str, model: str) -> pd.DataFrame:
    r = pd.read_csv(ROOT / "forecasts" / "competition" / file)
    return r[(r["origin"] == ORIGIN) & (r["model"] == model) & (r["window"] == "expanding")]


def _close(got_log, want_log, atol):
    """atol: absolute in logs; None: RECORDED_RTOL relative on the levels."""
    if atol is None:
        np.testing.assert_allclose(np.exp(got_log), np.exp(want_log), rtol=RECORDED_RTOL)
    else:
        np.testing.assert_allclose(got_log, want_log, rtol=0, atol=atol)


def _check_bvar(mine: pd.DataFrame, ref: pd.DataFrame, atol: float) -> None:
    assert len(ref) == 4 * 13
    for target, name in NAMES.items():
        r = ref[ref["target"] == target].sort_values("step")
        m = mine[mine["variable"] == name].sort_values("step")
        scale = 100.0 if "price" in name else 1.0
        for mine_col, ref_col in (("log_median", "log_forecast"), ("p10", "q10"), ("p90", "q90")):
            got = m[mine_col].to_numpy() if mine_col == "log_median" else np.log(m[mine_col].to_numpy() / scale)
            _close(got, r[ref_col].to_numpy(), atol)


def _check_dfm(mine: pd.DataFrame, ref: pd.DataFrame, atol: float) -> None:
    path = {t: ref[ref["target"] == t].sort_values("step")["log_forecast"].to_numpy()
            for t in ("FI_EXP_VOL_SA", "FI_EXP_VAL_SA", "FI_IMP_VOL_SA", "FI_IMP_VAL_SA")}
    want = {"export volume": path["FI_EXP_VOL_SA"], "import volume": path["FI_IMP_VOL_SA"],
            "export price": path["FI_EXP_VAL_SA"] - path["FI_EXP_VOL_SA"],
            "import price": path["FI_IMP_VAL_SA"] - path["FI_IMP_VOL_SA"]}
    for name, w in want.items():
        m = mine[mine["variable"] == name].sort_values("step")
        assert len(m) == 13
        _close(m["log_median"].to_numpy(), w, atol)


@pytest.mark.slow
def test_bvar_equals_the_research_code(run, reference):
    _check_bvar(pd.read_csv(run / "BVAR.csv"), reference[0], atol=1e-12)


@pytest.mark.slow
def test_dfm_equals_the_research_code(run, reference):
    _check_dfm(pd.read_csv(run / "DFM.csv"), reference[1], atol=1e-12)


@pytest.mark.slow
def test_bvar_close_to_recorded_b1_cpb_l2(run):
    _check_bvar(pd.read_csv(run / "BVAR.csv"), _recorded("r3b_expanding.csv", "B1-CPB-L2"), atol=None)


@pytest.mark.slow
def test_dfm_close_to_recorded_a2(run):
    _check_dfm(pd.read_csv(run / "DFM.csv"), _recorded("r2_expanding.csv", "A2"), atol=None)


# ----------------------------------------------------------------------------- leakage
def _tidy(tmp_path):
    raw, manifest = S1.read_downloads(pinned_downloads(tmp_path / "downloads"))
    quarterly = S1.national_accounts(raw)
    monthly, source_of = S1.monthly_indicators(raw)
    lags = S1.release_lags(monthly, source_of, manifest)
    return raw, quarterly, monthly, lags


@pytest.mark.slow
def test_inputs_ignore_data_after_the_cutoff(tmp_path):
    """Garbage in every month after an origin's cut-off (minus each lag) and in every
    quarter after the origin leaves both models' inputs unchanged."""
    raw, quarterly, monthly, lags = _tidy(tmp_path)
    weights = S1.cpb_region_weights(raw["BIS_EER_WEIGHTS_BROAD"])
    shares = S1.input_output_import_shares(raw)
    T = pd.Period("2019Q2", freq="Q")
    cut = S1.C.cutoff_month(T)
    rng = np.random.default_rng(0)
    m2 = monthly.copy()
    for c in m2.columns:
        late = m2.index > cut - 1 - lags[c]
        m2.loc[late, c] = rng.normal(50, 10, late.sum())
    q2 = quarterly.copy()
    q2.loc[q2.index > T] = rng.normal(50, 10, (int((q2.index > T).sum()), q2.shape[1]))
    # weights and input-output tables not yet published at T are garbage too
    lag_w = S1.LAGS["trade_weights_years"]
    lag_io = S1.LAGS["input_output_years"]
    w2 = {y: (({r: rng.uniform() for r in v[0]}, v[1]) if y + lag_w > T.year else v) for y, v in weights.items()}
    s2 = {y: ({k: rng.uniform() for k in v} if y + lag_io > T.year else v) for y, v in shares.items()}
    a, _ = S1.bvar_inputs(quarterly, monthly, lags, weights, shares, T)
    b, _ = S1.bvar_inputs(q2, m2, lags, w2, s2, T)
    pd.testing.assert_frame_equal(a, b)
    for x, y in zip(S1.dfm_inputs(quarterly, monthly, lags, T), S1.dfm_inputs(q2, m2, lags, T)):
        pd.testing.assert_frame_equal(x, y)


def test_ragged_edge_extension_known_answer():
    """Changes 1, 2, 3, ... (AR(1): d_t = 1 + d_{t-1}) are continued exactly."""
    idx = pd.period_range("2000Q1", periods=12, freq="Q")
    lvl = np.cumsum(np.arange(1.0, 13.0))
    q = pd.DataFrame({"a": lvl}, index=idx)
    q.loc[idx[-2:], "a"] = np.nan
    out, filled = S1.extend_ragged_edge(q, ["a"], idx[-1])
    assert filled == {"a": 2}
    np.testing.assert_allclose(out["a"].to_numpy(), lvl, rtol=1e-10)


# ----------------------------------------------------------------------------- BVAR maths
def test_bvar_pieces_equal_the_competition_code():
    """The rewritten prior, likelihood and pandemic scaling equal forecasting/competition/models.py."""
    from forecasting.competition import models as M
    rng = np.random.default_rng(1)
    Z = np.cumsum(rng.normal(size=(60, 4)), axis=0) + 5
    sig = rng.uniform(0.5, 2, 4)
    quarters = pd.period_range("2006Q1", periods=58, freq="Q")
    theta = (4.0, 2.5, 1.7, 0.6)
    np.testing.assert_array_equal(S2.pandemic_scale(quarters, theta), M._scale(quarters, theta))
    for p in (1, 2, 4):
        Yd, Xd = S2.prior_dummies(Z, sig, p, 0.3, 1.5, 0.8)
        Ydo, Xdo = M._dummies(Z, sig, p, 0.3, 1.5, 0.8)
        np.testing.assert_array_equal(Yd, Ydo)
        np.testing.assert_array_equal(Xd, Xdo)
        Y, X = S2.lagged(Z, p)
        s = S2.pandemic_scale(pd.period_range("2006Q1", periods=len(Y), freq="Q"), theta)
        mine, ref = S2.posterior(Y, X, Yd, Xd, s), M._logml(Y, X, Yd, Xd, s)
        for a, b in zip(mine, ref):
            np.testing.assert_array_equal(a, b)


def test_pandemic_scale_known_answer():
    q = pd.period_range("2019Q4", periods=6, freq="Q")
    np.testing.assert_allclose(S2.pandemic_scale(q, (3.0, 2.0, 1.5, 0.5)),
                               [1, 3, 2, 1.5, 1 + 0.5 * 0.5, 1 + 0.5 * 0.25])


# ----------------------------------------------------------------------------- output tables
def test_output_tables_known_answer():
    """Units, growth on a year earlier and annual growth on a hand-made path."""
    C = S1.C
    T = pd.Period("2025Q4", freq="Q")
    hist_q = pd.period_range("2024Q1", T, freq="Q")
    vol = np.log(np.r_[100.0] * np.ones(8))                    # flat 100 in 2024-2025
    price = np.log(np.ones(8) * 1.2)                           # deflator 120
    history = pd.DataFrame({"x_vol": vol, "x_p": price}, index=hist_q)
    fc_vol = np.log(110.0 * np.ones(len(C.forecast_quarters(T))))                # 110 from 2026Q1
    fc_p = np.log(1.32 * np.ones(len(C.forecast_quarters(T))))
    table = C.forecast_table("T", T, history, {"x_vol": {"median": fc_vol},
                                               "x_p": {"median": fc_p, "p10": fc_p, "p90": fc_p}})
    v = table[table["variable"] == "export volume"]
    p = table[table["variable"] == "export price"]
    np.testing.assert_allclose(v["median"], 110.0)
    np.testing.assert_allclose(p["median"], 132.0)            # 2015 = 100
    np.testing.assert_allclose(p["p10"], 132.0)
    np.testing.assert_allclose(v["yoy_pct"].iloc[:4], 10.0)    # 2026 vs 2025
    np.testing.assert_allclose(v["yoy_pct"].iloc[4:8], 0.0)    # 2027 vs 2026
    ann = C.annual_growth(table, history, T)
    assert len(C.forecast_quarters(T)) == 16                   # 2026Q1-2029Q4 from a Q4 origin
    assert len(C.forecast_quarters(T - 1)) == 13               # 2025Q4-2028Q4 from a Q3 origin
    assert list(ann.columns) == [2025, 2026, 2027, 2028, 2029]
    np.testing.assert_allclose(ann.loc["export volume"].to_numpy(), [0.0, 10.0, 0.0, 0.0, 0.0], atol=1e-12)
    np.testing.assert_allclose(ann.loc["export price"].to_numpy(), [0.0, 10.0, 0.0, 0.0, 0.0], atol=1e-12)


def test_bvar_runs_without_the_pandemic():
    """A sample ending before 2020Q3 runs with every pandemic scale fixed at 1."""
    rng = np.random.default_rng(2)
    idx = pd.period_range("2005Q1", "2019Q4", freq="Q")
    data = pd.DataFrame(np.cumsum(rng.normal(0, 0.01, (len(idx), 3)), axis=0), index=idx, columns=list("abc"))
    h = S2.fit_hyperparameters(data)
    assert h.pandemic == (1.0, 1.0, 1.0, 0.0)


# ----------------------------------------------------------------------------- downloading
def test_sources_match_the_pinned_requests():
    """Every request in SOURCES is the one data/series.toml records for the verified data."""
    from datalayer import sources
    from datalayer.registry import get
    for sid, (kind, r) in S1.SOURCES.items():
        s = get(sid)
        q = sources.module(s.source).build(s)
        if kind == "statfin":
            assert (q.url, q.json) == (S1.STATFIN + r["path"], {"query": r["query"], "response": {"format": "json-stat2"}}), sid
        elif kind == "tulli":
            assert q.url == S1.TULLI and list(q.params.items()) == list(r.items()), sid
        elif kind == "eurostat":
            assert (q.url, q.params) == (S1.EUROSTAT + r["dataset"], r["params"]), sid
        elif kind == "bis_csv":
            assert (q.url, q.params) == (r["url"], r["params"]), sid
        elif kind == "bis_weights":
            assert q.url == r["url"], sid
        elif kind == "unido":
            assert s.request["monthly"] == r, sid
        elif kind == "cpb":
            spreadsheet = s.request.get("link_pattern", r"\.xlsx?(\?|$)")     # datalayer.sources.cpb default
            assert q.url == r["page"] and s.request["hops"] + [spreadsheet] == r["hops"], sid
        else:
            raise AssertionError(f"{sid}: unknown kind {kind}")


def test_download_all_with_the_network_replaced(tmp_path, monkeypatch):
    """download_all with http() serving the pinned files (CPB through two link pages,
    UNIDO through its metadata call): every fetcher returns the pinned bytes, and the saved
    folder and its manifest read back."""
    from datalayer.load import raw_path
    from datalayer.registry import get
    import types
    pinned = {sid: raw_path(get(sid)).read_bytes() for sid in S1.SOURCES}
    current = {}

    def fake_http(method, url, **kw):
        sid = current["sid"]
        if sid == "WORLD_CPB_WTM_M":
            pages = {S1.CPB: b'<a href="/en/world-trade-monitor-october-2026">x</a>',
                     "https://www.cpb.nl/en/world-trade-monitor-october-2026": b'<a href="/sites/wtm.xlsx">f</a>'}
            body = pages.get(url, pinned[sid])
        elif sid.endswith("_UNIDO_IIP_SA_M") and "getDataset" in url:
            body = json.dumps({"id": 1, "periods": ["2005 M01", "2005"]}).encode()
        else:
            body = pinned[sid]
        return types.SimpleNamespace(content=body, url=url, status_code=200)

    def tracking(fetch):          # tell fake_http which series a request belongs to
        def run(request):
            current["sid"] = next(sid for sid, (_, r) in S1.SOURCES.items() if r is request)
            return fetch(request)
        return run

    monkeypatch.setattr(S1, "http", fake_http)
    monkeypatch.setattr(S1, "FETCHERS", {k: tracking(f) for k, f in S1.FETCHERS.items()})
    for sid, (kind, request) in S1.SOURCES.items():
        url, content, vintage = S1.FETCHERS[kind](request)
        assert content == pinned[sid], sid
    S1.download_all(tmp_path / "dl")
    raw, manifest = S1.read_downloads(tmp_path / "dl")
    assert set(raw) == set(S1.SOURCES) and set(manifest) == set(S1.SOURCES)
    assert manifest["FI_QNA_EXP_Q"]["vintage_is"] == "release date stated by the source"
    assert manifest["FI_BIS_EER_M"]["vintage_is"] == "download date"
    assert (tmp_path / "dl" / "WORLD_CPB_WTM_M.xlsx").exists() and (tmp_path / "dl" / "FI_BIS_EER_M.csv").exists()

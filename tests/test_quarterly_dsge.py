"""The self-contained DSGE folder (quarterly_dsge/): its copies of shared code are the
originals, it runs outside the repository, and on the pinned files it prepares exactly the
data and calibration of findsge/."""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FOLDER, ORIGIN = ROOT / "quarterly_dsge", "2026Q3"
COPIES = {"download.py": "quarterly/download.py",
          **{f"findsge/{m}.py": f"findsge/{m}.py" for m in ("__init__", "dataset", "model", "estimate", "analysis")},
          **{f"dsge/{m}.py": f"dsge/{m}.py" for m in ("__init__", "linear", "kalman")}}


def test_shared_code_is_a_copy_of_the_original():
    for mine, original in COPIES.items():
        assert (FOLDER / mine).read_bytes() == (ROOT / original).read_bytes(), \
            f"quarterly_dsge/{mine} differs from {original}: copy it again"
    here = {str(p.relative_to(FOLDER)) for p in FOLDER.rglob("*.py") if "runs" not in p.parts and ".venv" not in p.parts}
    assert here == set(COPIES) | {"common.py", "step1_data.py", "step2_estimate.py", "step3_results.py"}


def test_folder_imports_nothing_from_the_rest_of_the_repository():
    allowed = {"common", "download", "findsge", "dsge", "numpy", "pandas", "scipy", "requests", "openpyxl", "matplotlib"}
    for f in [FOLDER / m for m in COPIES] + list(FOLDER.glob("*.py")):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            mods = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and node.level == 0 else []
            for m in mods:
                top = m.split(".")[0]
                assert top in allowed or top in sys.stdlib_module_names, f"{f.name} imports {m}"
                if top in ("findsge", "dsge") and "." in m:
                    assert (FOLDER / (m.replace(".", "/") + ".py")).exists(), f"{f.name} imports {m}"


def sources() -> dict:
    """SOURCES of the folder's step 1, read in a separate process (its module names are the
    same as those of quarterly/)."""
    r = subprocess.run([sys.executable, "-c", "import json, step1_data as S; print(json.dumps(S.SOURCES))"],
                       cwd=FOLDER, capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def test_sources_match_the_pinned_requests():
    from datalayer import sources as src
    from datalayer.registry import get
    spec = importlib.util.spec_from_file_location("qd_download", FOLDER / "download.py")
    DL = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(DL)
    for sid, (kind, r) in sources().items():
        s = get(sid)
        q = src.module(s.source).build(s)
        if kind == "statfin":
            assert (q.url, q.json) == (DL.STATFIN + r["path"], {"query": r["query"], "response": {"format": "json-stat2"}}), sid
        elif kind == "eurostat":
            assert (q.url, q.params) == (DL.EUROSTAT + r["dataset"], r["params"]), sid
        elif kind == "bis_csv":
            assert (q.url, q.params) == (r["url"], r["params"]), sid
        elif kind == "bis_weights":
            assert q.url == r["url"], sid
        else:
            assert kind == "cpb" and q.url == r["page"], sid


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    """Step 1 run in a copy outside the repository, on the pinned files, with the
    competition's publication delay for CPB data (inferred from the vintage date)."""
    from datalayer.load import raw_path
    from datalayer.registry import get
    from forecasting.competition.data import full_data
    base = tmp_path_factory.mktemp("qd")
    scripts, downloads = base / "copy", base / "downloads"
    shutil.copytree(FOLDER, scripts, ignore=shutil.ignore_patterns("runs", "__pycache__", ".venv"))
    text, n = re.subn(r"(?m)^cpb = 1\b", f"cpb = {full_data().lags['world_trade']}",
                      (scripts / "settings.toml").read_text(encoding="utf-8"))
    assert n == 1
    (scripts / "settings.toml").write_text(text.replace("quick_draws = 200", "quick_draws = 20"), encoding="utf-8")
    downloads.mkdir()
    manifest = {}
    for sid in sources():
        s = get(sid)
        b = raw_path(s).read_bytes()
        name = f"{sid}{raw_path(s).suffix}"
        (downloads / name).write_bytes(b)
        manifest[sid] = {"file": name, "vintage": s.vintage, "sha256": hashlib.sha256(b).hexdigest()}
    (downloads / "manifest.json").write_text(json.dumps(manifest))
    step(scripts, "step1_data.py", "--from-folder", str(downloads), "--origin", ORIGIN)
    (folder,) = (scripts / "runs" / ORIGIN).iterdir()
    return scripts, folder


def step(scripts: Path, *args) -> str:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "QUARTERLY_DSGE_RUNS")}
    r = subprocess.run([sys.executable, *args], cwd=scripts, env=env, capture_output=True, text=True)
    assert r.returncode == 0, f"{args[0]} failed:\n{r.stdout[-2000:]}\n{r.stderr[-4000:]}"
    return r.stdout


@pytest.mark.slow
@pytest.mark.parametrize("origin", [ORIGIN, "2016Q2"])
def test_step1_equals_the_research_data(prepared, origin):
    """Also at an early origin, where every information-set cut removes data: findsge/data.py
    has its own no-leakage test (tests/test_findsge.py)."""
    from findsge import data as D
    scripts, folder = prepared
    if origin != ORIGIN:
        step(scripts, "step1_data.py", "--from-folder", str(scripts.parent / "downloads"), "--origin", origin)
        (folder,) = (scripts / "runs" / origin).iterdir()
    T = pd.Period(origin, freq="Q")
    mine = pd.read_csv(folder / "data" / "levels.csv", index_col="period").astype(float)
    mine.index = pd.PeriodIndex(mine.index, freq="Q")
    want = D.levels_at(T).loc[D.START:]
    np.testing.assert_allclose(mine.loc[want.index, want.columns], want, rtol=0, atol=1e-12)
    calib, ref = json.loads((folder / "data" / "calibration.json").read_text()), D.calibration(T, D.START)
    assert set(calib) == set(ref)
    for k, v in ref.items():
        assert calib[k] == pytest.approx(v, rel=1e-12), k
    info = json.loads((folder / "data" / "info.json").read_text())
    assert info["euro_to_finland"] == pytest.approx(D.euro_to_finland(T), rel=1e-12)


@pytest.mark.slow
def test_steps_2_and_3_run_and_refuse_a_stale_estimate(prepared):
    scripts, folder = prepared
    step(scripts, "step2_estimate.py", "--quick")
    out = step(scripts, "step3_results.py")
    assert "Energy prices 20% higher" in out
    fc = pd.read_csv(folder / "results" / "forecast.csv")
    assert len(fc) == 5 * 13 and (fc["p10"] < fc["median"]).all() and (fc["median"] < fc["p90"]).all()
    # units and yearly growth, by hand from levels.csv (logs)
    lev = np.exp(pd.read_csv(folder / "data" / "levels.csv", index_col="period").astype(float))
    x = fc[fc["variable"] == "export price"].reset_index(drop=True)
    scale = x["median"][0] / (1 + x["yoy_pct"][0] / 100) / lev["px"]["2025Q4"]      # what the table's units imply
    assert x["quarter"][0] == "2026Q4" and scale == pytest.approx(100, rel=1e-9)
    assert x["yoy_pct"][4] == pytest.approx(100 * (x["median"][4] / x["median"][0] - 1), abs=1e-9)
    # the best-fitting parameters are those of findsge/ on the same data
    from findsge import estimate as E
    from findsge.data import dataset
    mode = pd.read_csv(folder / "posterior" / "parameters.csv").set_index("parameter")["mode"]
    post = E.Posterior(dataset(ORIGIN))
    saved = np.load(ROOT / "findsge" / "output" / f"posterior_{ORIGIN}.npz")
    assert post.logpost_u(E.to_u(mode.to_numpy())) == pytest.approx(float(saved["logpost_mode"]), abs=0.05)
    # a full estimate is not replaced by --quick
    draws = dict(np.load(folder / "posterior" / "draws.npz"))
    np.savez_compressed(folder / "posterior" / "draws.npz", **draws | {"method": "Metropolis, test"})
    r = subprocess.run([sys.executable, "step2_estimate.py", "--quick"], cwd=scripts, capture_output=True, text=True)
    assert r.returncode != 0 and "holds a full estimate" in r.stderr
    levels = folder / "data" / "levels.csv"
    levels.write_text(levels.read_text() + "\n")
    r = subprocess.run([sys.executable, "step3_results.py"], cwd=scripts, capture_output=True, text=True)
    assert r.returncode != 0 and "Run step 2 again" in r.stderr


def test_the_printed_claim_about_price_bands_holds():
    import json
    res = json.loads((ROOT / "results" / "results.json").read_text(encoding="utf-8"))["results"]
    assert "they held fewer than 80%" in (ROOT / "quarterly_dsge" / "step3_results.py").read_text(encoding="utf-8")
    assert all(res[f"findsge.backtest.{v}.{g}.cover_dsge"]["value"] < 80 for v in ("px", "pm") for g in ("nowcast", "short", "medium"))

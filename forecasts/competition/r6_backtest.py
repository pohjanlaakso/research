#!/usr/bin/env python3
"""Round six backtest runner (settings_r6.toml). One job = one model group and a chunk of
the origins; every (model, window, origin) is written to its own file under
forecasts/competition/r6/parts/ and skipped if it exists, so runs resume.

    python forecasts/competition/r6_backtest.py <job> [chunk nchunks] [--workers 4]

jobs: mf-expanding, mf-rolling, mf-late (MF-OSV with the cut-off one and two months later,
expanding window), small (B1-CPB-L2 with its draws, Q-OSV and A1, both windows).
Run in the r6-backtest workflow (.github/workflows/r6-backtest.yml) or locally.
"""
from __future__ import annotations

import os

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

import argparse  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import warnings  # noqa: E402
from concurrent.futures import ProcessPoolExecutor  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
PARTS = ROOT / "forecasts" / "competition" / "r6" / "parts"
# files whose content determines a part's numbers, per model; a part is reused only if it
# was made with the same content (reviews 90514e1b F1, baf29850 F2)
_COMMON = ["forecasting/competition/round6.py", "forecasting/competition/data.py", "forecasting/competition/models.py",
           "forecasting/competition/backtest.py", "forecasting/competition/settings.toml",
           "forecasting/competition/settings_r3.toml", "forecasting/competition/settings_r6.toml",
           "data/series.toml", "requirements.txt"]
CODE = {
    "OSV": _COMMON + ["forecasting/competition/mfosv.py", "forecasting/competition/round3.py",
                      "forecasting/competition/round4.py"],
    "B1-CPB-L2": _COMMON + ["forecasting/competition/round3.py", "forecasting/competition/round4.py"],
    "A1": _COMMON + ["forecasting/competition/bridge.py", "forecasting/competition/mfosv.py"],
}


def fingerprint(model: str) -> str:
    import hashlib
    key = "A1" if model == "A1" else ("B1-CPB-L2" if model == "B1-CPB-L2" else "OSV")
    h = hashlib.sha256()
    for f in CODE[key]:
        h.update(f.encode()); h.update((ROOT / f).read_bytes())
    return h.hexdigest()[:16]


def part_ok(stem: Path, fp: str | None = None) -> bool:
    js, csv = stem.with_suffix(".json"), stem.with_suffix(".csv")
    if not (js.exists() and csv.exists()):
        return False
    if fp is None:
        fp = fingerprint(stem.name.split("_")[0])
    try:
        if json.loads(js.read_text()).get("code") != fp:
            return False
        return len(pd.read_csv(csv)) == 52               # 4 targets x 13 steps
    except Exception:
        return False

JOBS = {
    "mf-expanding": [("MF-OSV", "expanding", 0)],
    "mf-rolling": [("MF-OSV", "rolling", 0)],
    "mf-late": [("MF-OSV-late1", "expanding", 1), ("MF-OSV-late2", "expanding", 2)],
    "small": [(m, w, 0) for w in ("expanding", "rolling") for m in ("B1-CPB-L2", "Q-OSV", "A1")],
}


def _jsonable(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        if isinstance(v, np.ndarray):
            continue                                   # A_mean, outlier_prob: not stored
        if isinstance(v, dict):
            v = _jsonable(v)
        elif isinstance(v, (np.floating, np.integer)):
            v = v.item()
        out[k] = v
    return out


def one(task) -> str:
    model, window, late, T = task
    warnings.simplefilter("ignore")
    from forecasting.competition import bridge as BR
    from forecasting.competition import round6 as R6
    from forecasting.competition.data import full_data
    T = pd.Period(T, freq="Q")
    stem = PARTS / f"{model}_{window}_{T}"
    fp = fingerprint(model)
    if part_ok(stem, fp):
        return f"skip {stem.name}"
    full = full_data()
    seed = R6.MF["seed"] + T.ordinal + (0 if window == "expanding" else 100003) + 7 * late
    if model.startswith("MF-OSV"):
        qp, info = R6.mf_osv(full, T, window, late=late, seed=seed)
        rows = R6.rows_from_paths(T, window, model, qp, R6.MF_ORDER)
    elif model == "Q-OSV":
        paths, names, info = R6.q_osv(full, T, window, seed=seed)
        rows = R6.rows_from_paths(T, window, model, paths, names)
    elif model == "B1-CPB-L2":
        paths, names, info = R6.b1_cpb_l2(full, T, window)
        rows = R6.rows_from_paths(T, window, model, paths, names)
    elif model == "A1":
        out, info = BR.a1_origin(full, T, window)
        rows = []
        from forecasting.competition import models as M
        for tgt, (allp, point) in out.items():
            qs = np.quantile(allp, R6.QUANTS, axis=0)
            for s in range(1, M.H + 1):
                rows.append((str(T), window, tgt, model, s, str(T + s), float(point[s - 1]),
                             float(np.quantile(allp[:, s - 1], 0.1)), float(np.quantile(allp[:, s - 1], 0.9)),
                             *[float(v) for v in qs[:, s - 1]]))
    else:
        raise KeyError(model)
    df = pd.DataFrame(rows, columns=R6.COLS)
    PARTS.mkdir(parents=True, exist_ok=True)
    info = dict(info); info["code"] = fp
    stem.with_suffix(".json").unlink(missing_ok=True)    # review baf29850 F3: JSON (fingerprint) last
    tmp = stem.with_name(stem.name + ".csv.tmp")
    df.to_csv(tmp, index=False, float_format="%.10g")
    tmp.replace(stem.with_suffix(".csv"))
    tmpj = stem.with_name(stem.name + ".json.tmp")
    tmpj.write_text(json.dumps(_jsonable(info), indent=1, default=str))
    tmpj.replace(stem.with_suffix(".json"))
    new = os.environ.get("R6_NEW_DIR")                   # the workflow uploads only parts made in this job
    if new:
        Path(new).mkdir(parents=True, exist_ok=True)
        for suf in (".csv", ".json"):
            (Path(new) / stem.with_suffix(suf).name).write_bytes(stem.with_suffix(suf).read_bytes())
    return f"done {stem.name}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("job", choices=sorted(JOBS))
    ap.add_argument("chunk", nargs="?", type=int, default=0)
    ap.add_argument("nchunks", nargs="?", type=int, default=1)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--origins", default="", help="comma-separated origins (default: all)")
    a = ap.parse_args()
    from forecasting.competition.backtest import origins
    from forecasting.competition.data import full_data
    ors = [str(T) for T in origins(full_data())]
    if a.origins:
        ors = [o for o in ors if o in a.origins.split(",")]
    tasks = [(m, w, late, T) for (m, w, late) in JOBS[a.job] for T in ors]
    tasks = tasks[a.chunk::a.nchunks]
    # biggest (latest) origins first for better packing
    tasks.sort(key=lambda t: t[3], reverse=True)
    with ProcessPoolExecutor(a.workers) as ex:
        for msg in ex.map(one, tasks):
            print(msg, flush=True)


if __name__ == "__main__":
    main()

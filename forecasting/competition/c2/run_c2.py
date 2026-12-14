#!/usr/bin/env python3
"""C2 foundation-model competitors (settings_r2.toml [models.C2]); GitHub Actions only.

    python forecasting/competition/c2/run_c2.py <CODE> <window>

CODE is a candidate code (CHR, TFM, MOI, TOT, TST); window is expanding or rolling. For
every origin T of round one:

- C2Z-<CODE>: zero-shot forecast of the target's log level from its own history up to T
  (rolling window: the last rolling_quarters quarters only); univariate.
- C2H-<CODE>: B1's one-step errors known at T (origins o in the window with o + 1 <= T,
  error = y_{o+1} - B1's step-1 forecast at o, B1 from forecasts/competition/<window>.csv)
  are forecast 13 steps ahead; forecast = B1's path at T plus the predicted error path.
  With fewer than MIN_ERRORS known errors, C2H = B1 (no correction), as C3 does.

Point = predictive median, interval = 10th and 90th predictive percentiles. Weights come
only from huggingface.co at the revision pinned in forecasts/competition/c2/lock.toml;
the sha256 of every downloaded weight file must equal lock.toml's (the run stops otherwise)
and is also written to the output's meta file.
Writes forecasts/competition/c2/<CODE>_<window>.csv and .meta.toml.
"""
from __future__ import annotations

import hashlib
import os
import sys
import tomllib
from pathlib import Path

for _k, _v in {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}.items():
    os.environ.setdefault(_k, _v)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from forecasting.competition.backtest import _start, library_versions, origins  # noqa: E402
from forecasting.competition.data import full_data  # noqa: E402
from forecasting.competition.models import H, TARGETS  # noqa: E402

OUT = ROOT / "forecasts" / "competition" / "c2"
LOCK = tomllib.loads((OUT / "lock.toml").read_text())
SEED = 20261214
MIN_ERRORS = 8
QS = (0.1, 0.5, 0.9)
QUARTER_SECONDS = 7889238   # 365.2425 / 4 days


def _torch_det():
    import torch
    torch.manual_seed(SEED)
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True, warn_only=True)


def adapter(code: str, repo: str, rev: str):
    """Returns f(context: 1-D float array) -> array (3, H) of the 10th, 50th, 90th percentiles."""
    import torch
    _torch_det()
    if code == "CHR":
        from chronos import Chronos2Pipeline
        pipe = Chronos2Pipeline.from_pretrained(repo, revision=rev, device_map="cpu")

        def f(ctx):
            q, _ = pipe.predict_quantiles([torch.tensor(ctx, dtype=torch.float32)[None, :]],
                                          prediction_length=H, quantile_levels=list(QS))
            a = np.asarray(q[0] if isinstance(q, (list, tuple)) else q, dtype=float).reshape(-1, H, len(QS))[0]
            return a.T
        return f
    if code == "TFM":
        import timesfm
        m = timesfm.TimesFM_2p5_200M_torch.from_pretrained(repo, revision=rev, torch_compile=False)
        m.compile(timesfm.ForecastConfig(max_context=1024, max_horizon=256, normalize_inputs=True,
                                         use_continuous_quantile_head=True, force_flip_invariance=True,
                                         infer_is_positive=False, fix_quantile_crossing=True))

        def f(ctx):
            _, qf = m.forecast(horizon=H, inputs=[np.asarray(ctx, dtype=float)])
            qf = np.asarray(qf)[0]               # (H, 10): mean, then the 10th..90th percentiles
            return np.vstack([qf[:, 1], qf[:, 5], qf[:, 9]])
        return f
    if code == "MOI":
        from uni2ts.model.moirai2 import Moirai2Forecast, Moirai2Module
        mod = Moirai2Module.from_pretrained(repo, revision=rev)
        levels = [round(float(x), 4) for x in getattr(mod, "quantile_levels", ())]
        if not levels:
            raise SystemExit("Moirai 2: module has no quantile_levels; cannot map percentiles")
        idx = [levels.index(q) for q in QS]

        def f(ctx):
            model = Moirai2Forecast(prediction_length=H, target_dim=1, feat_dynamic_real_dim=0,
                                    past_feat_dynamic_real_dim=0, context_length=len(ctx), module=mod)
            out = np.asarray(model.predict(past_target=[np.asarray(ctx, dtype=float)[:, None]]))
            out = out.reshape(out.shape[0], len(levels), H)[0]
            return out[idx]
        return f
    if code == "TOT":
        from toto.data.util.dataset import MaskedTimeseries
        from toto.inference.forecaster import TotoForecaster
        from toto.model.toto import Toto
        toto = Toto.from_pretrained(repo, revision=rev)
        fc = TotoForecaster(toto.model)

        def f(ctx):
            torch.manual_seed(SEED)
            s = torch.tensor(np.asarray(ctx, dtype=np.float32))[None, :]
            inp = MaskedTimeseries(series=s, padding_mask=torch.ones_like(s, dtype=torch.bool),
                                   id_mask=torch.zeros_like(s), timestamp_seconds=torch.zeros_like(s),
                                   time_interval_seconds=torch.full((1,), QUARTER_SECONDS))
            r = fc.forecast(inp, prediction_length=H, num_samples=200, samples_per_batch=200)
            return np.vstack([np.asarray(r.quantile(q), dtype=float).reshape(-1)[:H] for q in QS])
        return f
    if code == "TST":
        from timestral import TimestralForecaster
        m = TimestralForecaster.from_pretrained(repo, device="cpu", revision=rev)

        def f(ctx):
            r = m.forecast(np.asarray(ctx, dtype=float), prediction_length=H)
            return np.vstack([np.asarray(r.quantile(0.1), dtype=float).reshape(-1)[:H],
                              np.asarray(r.median, dtype=float).reshape(-1)[:H],
                              np.asarray(r.quantile(0.9), dtype=float).reshape(-1)[:H]])
        return f
    raise SystemExit(f"unknown candidate {code}")


def weight_hashes(repo: str, rev: str) -> dict:
    from huggingface_hub import snapshot_download
    d = Path(snapshot_download(repo, revision=rev))
    out = {}
    for p in sorted(d.rglob("*")):
        if p.is_file() and p.suffix in (".safetensors", ".bin", ".pt", ".ckpt"):
            out[str(p.relative_to(d))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def first_origin() -> pd.Period:
    """Round one's first backtest origin, from settings.toml [backtest] (code review 41, F7)."""
    s = tomllib.loads((ROOT / "forecasting" / "competition" / "settings.toml").read_text())
    return pd.Period(s["backtest"]["first_origin"], freq="Q")


def check_r1(r1: pd.DataFrame, window: str) -> None:
    """Round one's CSV must match the check sums its own run wrote (as hyptest.check_csv)."""
    meta = tomllib.loads((ROOT / "forecasts" / "competition" / f"{window}.meta.toml").read_text())
    want = meta["sum_log_forecast"]["B1"]
    got = float(r1[r1["model"] == "B1"]["log_forecast"].sum())
    if not np.isclose(got, want, rtol=1e-10, atol=0):
        raise SystemExit(f"{window}.csv does not match its B1 check sum: {got} vs {want}")


def b1_errors(y: pd.Series, b1: pd.Series, tgt: str, T: pd.Period, first: pd.Period) -> list:
    """B1's one-step errors known at T: origins o from max(first, start of y) to T - 1 with
    the outcome y_{o+1} in y (y holds only data up to T), error = y_{o+1} - B1's step-1
    forecast made at o."""
    errs = []
    for o in pd.period_range(max(y.index[0], first), T - 1, freq="Q"):
        k = (tgt, str(o), 1)
        if k in b1.index and (o + 1) in y.index and o + 1 <= T:
            errs.append(float(y.loc[o + 1] - b1[k]))
    return errs


def main(code: str, window: str) -> None:
    c = LOCK[code]
    repo, rev = c["repo"], c["revision"]
    hashes = weight_hashes(repo, rev)
    if "sha256" not in c:
        raise SystemExit(f"{code}: lock.toml has no sha256 table; record the weight hashes before any run")
    if c["sha256"] != hashes:
        raise SystemExit(f"{code}: weight files differ from lock.toml")
    f = adapter(code, repo, rev)
    full = full_data()
    r1 = pd.read_csv(ROOT / "forecasts" / "competition" / f"{window}.csv")
    check_r1(r1, window)   # code review 41, F10
    first = first_origin()
    b1 = r1[r1["model"] == "B1"].set_index(["target", "origin", "step"])["log_forecast"]
    rows, ncorr = [], 0
    for T in origins(full):
        start = _start(window, T)
        for tgt, col in TARGETS.items():
            y = full.q[col].loc[:T].dropna()
            if start is not None:
                y = y.loc[start:]
            z = f(y.to_numpy())
            b1T = np.array([b1[(tgt, str(T), s)] for s in range(1, H + 1)])
            errs = b1_errors(y, b1, tgt, T, first)
            if len(errs) >= MIN_ERRORS:
                e = f(np.array(errs)); ncorr += 1
            else:
                e = np.zeros((3, H))
            for s in range(1, H + 1):
                rows.append((str(T), window, tgt, f"C2Z-{code}", s, str(T + s), z[1, s - 1], z[0, s - 1], z[2, s - 1]))
                rows.append((str(T), window, tgt, f"C2H-{code}", s, str(T + s), b1T[s - 1] + e[1, s - 1],
                             b1T[s - 1] + e[0, s - 1], b1T[s - 1] + e[2, s - 1]))
        print(T, flush=True)
    df = pd.DataFrame(rows, columns=["origin", "window", "target", "model", "step", "period",
                                     "log_forecast", "q10", "q90"])
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / f"{code}_{window}.csv", index=False, float_format="%.17g")
    import importlib.metadata as md
    pk = {"CHR": "chronos-forecasting", "TFM": "timesfm", "MOI": "uni2ts", "TOT": "toto-ts", "TST": "timestral"}[code]
    libs = {**library_versions(), "torch": md.version("torch"), pk: md.version(pk)}
    (OUT / f"{code}_{window}.meta.toml").write_text(
        f'repo = "{repo}"\nrevision = "{rev}"\nhybrid_origins_corrected = {ncorr}\n'
        + "\n[weights_sha256]\n" + "".join(f'"{k}" = "{v}"\n' for k, v in hashes.items())
        + "\n[sum_log_forecast]\n" + "".join(
            f'"{m}" = {float(df[df["model"] == m]["log_forecast"].sum())!r}\n' for m in df["model"].unique())
        + "\n[libraries]\n" + "".join(f'"{k}" = "{v}"\n' for k, v in libs.items()))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

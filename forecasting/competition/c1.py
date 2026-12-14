#!/usr/bin/env python3
"""C1 regularised recurrent network (settings.toml [models.C1]); runs in GitHub Actions
(torch cannot be installed in the cloud session).

    python forecasting/competition/c1.py <window>

At each origin T and target: inputs per quarter t are the F1 feature row of
forecasting/competition/round2.py (each indicator's three monthly log changes as published
at t's cut-off, dy_t, dy_{t-1}, yoy_t: the unrestricted-MIDAS layout), standardised with
the window's training rows (unpublished months = 0 after standardising). A sample is the
sequence of the SEQ quarters ending at t; its output is the vector of y_{t+s} - y_t for
s = 1..13 (multi-output, direct). Targets whose outcome is not published by T are masked.
Time-ordered split: target entries with outcome in the last validation_quarters quarters
up to T are the validation block. One LSTM layer, hidden size chosen from settings by
validation MAE, dropout 0.2 on the LSTM output, Adam (learning rate 0.001), at most 500
epochs, early stopping after 20 epochs without validation gain (the best epoch's weights
are kept); ensemble of 10 seeds; forecast = ensemble mean; 80% interval = the ensemble's
10th/90th percentile offsets plus the 10th/90th percentiles of the ensemble mean's
validation residuals for that step (settings: "ensemble plus residual quantiles").
"""
from __future__ import annotations

import os
import sys
import tomllib
from pathlib import Path

for _k, _v in {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}.items():
    os.environ.setdefault(_k, _v)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from forecasting.competition import models as M  # noqa: E402
from forecasting.competition.backtest import _start, library_versions, origins  # noqa: E402
from forecasting.competition.data import at_origin, full_data  # noqa: E402
from forecasting.competition.round2 import f_features, monthly_at_origin  # noqa: E402

S = tomllib.loads((ROOT / "forecasting" / "competition" / "settings.toml").read_text())
P = S["models"]["C1"]
VAL = int(S["leakage"]["validation_quarters"])
SEQ = 8          # quarters per input sequence
SEED0 = 20261214
MIN_RESID = 5     # validation residuals per step needed; else all published entries
OUT = ROOT / "forecasts" / "competition" / "c1"


def samples(X: pd.DataFrame, y: pd.Series, T: pd.Period):
    """Sequences ending at quarters t <= T (complete feature history of SEQ quarters),
    targets (13) with a mask for published outcomes and a validation flag per entry."""
    qs = list(X.index)
    seqs, tg, mk, vf, ends = [], [], [], [], []
    for i in range(SEQ - 1, len(qs)):
        t = qs[i]
        if pd.isna(X.loc[t, "dy"]) or pd.isna(X.loc[qs[i - SEQ + 1], "dy"]):
            continue
        seqs.append(X.iloc[i - SEQ + 1:i + 1].to_numpy(dtype=float))
        tv, m, v = np.zeros(M.H), np.zeros(M.H, bool), np.zeros(M.H, bool)
        for s in range(1, M.H + 1):
            if t + s <= T and (t + s) in y.index:
                tv[s - 1] = y.loc[t + s] - y.loc[t]; m[s - 1] = True; v[s - 1] = (t + s) > T - VAL
        tg.append(tv); mk.append(m); vf.append(v); ends.append(t)
    return np.array(seqs), np.array(tg), np.array(mk), np.array(vf), ends


def fit_member(Xs, Y, trm, vam, hidden, seed):
    import torch
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True, warn_only=True)

    class Net(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = torch.nn.LSTM(Xs.shape[2], hidden, num_layers=P["layers"], batch_first=True)
            self.drop = torch.nn.Dropout(P["dropout"])
            self.head = torch.nn.Linear(hidden, M.H)

        def forward(self, x):
            h, _ = self.lstm(x)
            return self.head(self.drop(h[:, -1, :]))

    net = Net()
    opt = torch.optim.Adam(net.parameters(), lr=P["optimizer"]["learning_rate"])
    x = torch.tensor(Xs, dtype=torch.float32)
    yt = torch.tensor(Y, dtype=torch.float32)
    tm = torch.tensor(trm, dtype=torch.float32)
    vm = torch.tensor(vam, dtype=torch.float32)
    best, best_state, since = np.inf, None, 0
    for _ in range(P["max_epochs"]):
        net.train(); opt.zero_grad()
        loss = (((net(x) - yt) ** 2) * tm).sum() / tm.sum().clamp(min=1)
        loss.backward(); opt.step()
        net.eval()
        with torch.no_grad():
            vl = float(((net(x) - yt).abs() * vm).sum() / vm.sum().clamp(min=1))
        if vl < best - 1e-12:
            best, since = vl, 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            since += 1
            if since >= P["early_stop_patience"]:
                break
    net.load_state_dict(best_state)
    net.eval()
    return net, best


def origin_c1(full, T, window):
    import torch
    start = _start(window, T)
    o = at_origin(full, T, start)
    mon = monthly_at_origin(full, T, start)
    rows = []
    for tgt, col in M.TARGETS.items():
        y = (o.q.loc[start:] if start is not None else o.q)[col].loc[:T]
        X = f_features(o, mon, full.lags, tgt, start)
        Xs, Y, mk, vf, ends = samples(X, y, T)
        trm, vam = mk & ~vf, mk & vf
        # standardise with the training rows only (window, outcome before the validation block)
        rows_tr = np.where(trm.any(1))[0]
        flat = Xs[rows_tr].reshape(-1, Xs.shape[2])
        mu, sd = np.nanmean(flat, 0), np.nanstd(flat, 0)
        mu = np.where(np.isnan(mu), 0, mu); sd = np.where(~(sd > 0), 1, sd)
        Z = np.nan_to_num((Xs - mu) / sd, nan=0.0)
        if vam.sum() == 0:
            vam = trm      # no validation entries: stop on the training loss (early origins)
        res = {}
        for hdn in P["hidden"]:
            nets = [fit_member(Z, Y, trm, vam, hdn, SEED0 + k) for k in range(P["seeds"])]
            res[hdn] = (np.mean([b for _, b in nets]), [n for n, _ in nets])
        hdn = min(res, key=lambda h: res[h][0])
        xT = torch.tensor(Z[[ends.index(T)]], dtype=torch.float32)
        with torch.no_grad():
            preds = np.array([n(xT).numpy()[0] for n in res[hdn][1]])
            # residuals of the ensemble mean on the validation entries (outcomes published by T,
            # not used to fit the weights); all published entries when there are too few
            fit = np.mean([n(torch.tensor(Z, dtype=torch.float32)).numpy() for n in res[hdn][1]], axis=0)
        yT = float(y.loc[T])
        mean = preds.mean(0)
        # settings [models.C1]: interval = ensemble plus residual quantiles: the ensemble's
        # 10th/90th percentile offsets plus the 10th/90th percentiles of the residuals, per step
        lo, hi = np.empty(M.H), np.empty(M.H)
        for k in range(M.H):
            use = vam[:, k] if vam[:, k].sum() >= MIN_RESID else mk[:, k]
            e = Y[use, k] - fit[use, k]
            rq = np.quantile(e, [0.1, 0.9]) if len(e) else np.zeros(2)
            lo[k] = mean[k] + (np.quantile(preds[:, k], 0.1) - mean[k]) + rq[0]
            hi[k] = mean[k] + (np.quantile(preds[:, k], 0.9) - mean[k]) + rq[1]
        for s in range(1, M.H + 1):
            rows.append((str(T), window, tgt, "C1", s, str(T + s), float(yT + mean[s - 1]),
                         float(yT + lo[s - 1]), float(yT + hi[s - 1])))   # float64, not float32
    return rows


def main(window: str) -> None:
    import torch
    torch.set_num_threads(1)
    full = full_data()
    rows = []
    for T in origins(full):
        rows += origin_c1(full, T, window)
        print(T, flush=True)
    df = pd.DataFrame(rows, columns=["origin", "window", "target", "model", "step", "period",
                                     "log_forecast", "q10", "q90"])
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / f"C1_{window}.csv", index=False, float_format="%.17g")
    # check sum of the CSV as written (read back), so readers can check it at rtol 1e-10
    # (code review 41, F6: a float32 sum of the in-memory frame missed that bound)
    df = pd.read_csv(OUT / f"C1_{window}.csv")
    import importlib.metadata as md
    libs = {**library_versions(), "torch": md.version("torch")}
    (OUT / f"C1_{window}.meta.toml").write_text(
        "[sum_log_forecast]\n" + f'C1 = {float(df["log_forecast"].sum())!r}\n'
        + "\n[libraries]\n" + "".join(f'"{k}" = "{v}"\n' for k, v in libs.items()))


if __name__ == "__main__":
    main(sys.argv[1])

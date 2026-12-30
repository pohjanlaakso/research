"""Step 2 of 3: estimate the DSGE on the data step 1 prepared.

    python step2_estimate.py            # full posterior: over an hour on four cores
    python step2_estimate.py --quick    # a few minutes: draws from a normal approximation
                                        # around the best-fitting parameters
    options: --origin 2026Q4  --run <date>_<time>

Writes posterior/draws.npz and posterior/parameters.csv in the run's folder.
"""
from __future__ import annotations

import argparse
import sys

import common as C  # sets the numerical environment before numpy is imported

import numpy as np
import pandas as pd

from findsge import estimate as E
from findsge import model as Mo


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--origin")
    ap.add_argument("--run")
    ap.add_argument("--quick", action="store_true", help="normal approximation instead of the full posterior")
    a = ap.parse_args()
    folder, S = C.pick_run(a.origin, a.run), C.SETTINGS["estimation"]
    out = folder / "posterior"
    if a.quick and (out / "draws.npz").exists() and "Metropolis" in str(np.load(out / "draws.npz")["method"]):
        sys.exit(f"{out} holds a full estimate; --quick would replace it. Delete that folder first if you want that.")
    started, ds = C.fingerprint(folder), C.read_dataset(folder)
    print(f"Estimating on {ds.obs.index[0]}-{ds.T} ({folder})", flush=True)
    post = E.Posterior(ds)
    th, lp = E.best_mode(post)
    print(f"best-fitting parameters found (log posterior {lp:.2f})", flush=True)
    if a.quick:
        draws, flat = E.normal_draws(post, th, S["quick_draws"], S["seed"])
        r = {"draws": draws[None]}
        note = "normal approximation (--quick)" + (
            f"; {flat} direction(s) of the parameters are nearly flat, so their spread is only a guess" if flat else "")
    else:
        r = E.sample(ds, th, E.Sampler(seed=S["seed"], chains=S["chains"], draws=S["draws"], burn=S["burn"],
                                       thin=S["thin"]))
        note = (f"Metropolis, largest split R-hat {r['rhat'].max():.3f} (should be below 1.05), fewest "
                f"effective draws {r['ess'].min():.0f} ({Mo.NAMES[int(r['ess'].argmin())]})")
    if C.fingerprint(folder) != started:
        sys.exit("The data or the model code changed during the estimation: run step 2 again")
    out.mkdir(exist_ok=True)
    np.savez_compressed(out / "draws.npz", mode=th, fingerprint=started, method=note, **r)
    draws = r["draws"].reshape(-1, len(th))
    q = np.quantile(draws, [0.1, 0.5, 0.9], axis=0)
    pd.DataFrame({"parameter": Mo.NAMES, "meaning": [P[6] for P in Mo.PARAMS], "prior_mean": [P[2] for P in Mo.PARAMS],
                  "mode": th, "median": q[1], "p10": q[0], "p90": q[2]}).to_csv(out / "parameters.csv", index=False)
    print(f"{note}\nwrote {out}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""How much do the choices the data cannot settle matter?

    python findsge/sensitivity.py       (about five minutes on four cores)

Three parameters keep close to their priors: the export and import price elasticities and
the inverse labour supply elasticity. Each is fixed in turn at the 5th and 95th percentile
of its prior, and all others are re-estimated (posterior mode). A further case asks whether
the long estimated price and wage durations depend on how Calvo pricing is written: with
real rigidity (firms and unions dislike moving away from their rivals), the response of
prices to costs is a fixed fraction of the plain Calvo slope at the same duration. The fraction,
one sixth, is an illustration, not an estimate. Writes findsge/output/sensitivity.csv.
"""
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ[_k] = _v

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from concurrent.futures import ProcessPoolExecutor  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

from findsge import analysis as A  # noqa: E402
from findsge import estimate as E  # noqa: E402
from findsge import model as Mo  # noqa: E402
from findsge.data import dataset, euro_to_finland  # noqa: E402
from findsge.meta import ORIGIN, fingerprint, write_meta  # noqa: E402

OUT, RIGIDITY = ROOT / "findsge" / "output", 1 / 6


class Fixed:
    """The posterior with one parameter held at a value (a unit normal around it keeps the
    search from moving it)."""
    def __init__(self, post, name, value):
        th = E.prior_mean()
        self.post, self.j = post, Mo.NAMES.index(name)
        th[self.j] = value
        self.u = E.to_u(th)[self.j]

    def logpost_u(self, u):
        v = np.array(u, float)
        v[self.j] = self.u
        return self.post.logpost_u(v) - 0.5 * (u[self.j] - self.u) ** 2


def prior_quantile(name: str, q: float) -> float:
    kind, m, s = next(P[1:4] for P in Mo.PARAMS if P[0] == name)
    if kind != "gamma":
        raise ValueError(f"{name}: only gamma priors are handled")
    return float(stats.gamma.ppf(q, (m / s) ** 2, scale=s ** 2 / m))


CASES = {"baseline": None, "real_rigidity": None,
         **{f"{p}_{lab}": (p, prior_quantile(p, q)) for p in ("eta_x", "sigma_m", "phi_n")
            for lab, q in (("low", 0.05), ("high", 0.95))}}


def one(case: str) -> list:
    ds = dataset(ORIGIN)
    if case == "real_rigidity":
        ds.calib = ds.calib | {"fixed": {"rigidity": RIGIDITY}}
    post, start = E.Posterior(ds), E.start_point()
    if CASES[case]:
        name, value = CASES[case]
        start[Mo.NAMES.index(name)] = value
        th, _ = E.mode(Fixed(post, name, value), start)
        th[Mo.NAMES.index(name)] = value
    else:
        th, _ = E.mode(post, start)
    p, ss = Mo.unpack(th), post.ss(th)
    rows = [("loglik", post.loglik(th), "log points"),
            *((f"value_{k}", p[k], "parameter") for k in ("eta_x", "sigma_m", "phi_n")),
            *((f"duration_{k}", 1 / (1 - p[f"xi_{k}"]), "quarters") for k in ("p", "w"))]
    for nm, f in A.scenarios(euro_to_finland(ds.T)).items():
        d = 100 * f(ss, ds.calib["shares"])
        rows += [(f"{nm}.{v}.first_year", d[v].iloc[:4].mean(), "percent") for v in ("y", "x", "m")]
        rows += [(f"{nm}.y.third_year", d["y"].iloc[8:12].mean(), "percent"),
                 (f"{nm}.pc.after_four_quarters", d["pc"].iloc[3], "percent")]
    return [(case, *r) for r in rows]


def main() -> None:
    with ProcessPoolExecutor(4) as ex:
        rows = [r for rs in ex.map(one, CASES) for r in rs]
    pd.DataFrame(rows, columns=["case", "quantity", "value", "units"]).to_csv(
        OUT / "sensitivity.csv", index=False, float_format="%.10g")
    write_meta(OUT / "sensitivity.meta.toml", fingerprint("sensitivity") | {"n_cases": len(CASES)})


if __name__ == "__main__":
    main()

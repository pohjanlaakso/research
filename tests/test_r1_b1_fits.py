"""Stored B1 hyperparameters (forecasts/competition/r1_b1_fits.json, models.b1 `stored`)."""
import json

import numpy as np
import pandas as pd
import pytest

from forecasting.competition import backtest as B
from forecasting.competition import models as M
from forecasting.competition.data import at_origin, full_data

T0 = pd.Period("2014Q1", freq="Q")     # expanding origin where the optimiser's report differs by CPU


@pytest.fixture(scope="module")
def full():
    return full_data()


@pytest.fixture(scope="module")
def fits():
    return json.loads(B.B1_FITS.read_text())


def test_every_origin_has_a_stored_fit(full, fits):
    want = [str(T) for T in B.origins(full)]
    assert {w: list(f) for w, f in fits.items()} == {"expanding": want, "rolling": want}


def test_stored_fit_sets_the_forecast(full, fits):
    o, fit = at_origin(full, T0), fits["expanding"][str(T0)]
    out = M.b1(o, draws=20, stored=fit)
    assert out.attrs["fit"] == fit and out.attrs["opt_success"] == fit["opt_success"]
    assert np.isclose(out.attrs["hyper"]["lambda"], np.exp(fit["v"][0]), rtol=1e-12)


def test_stored_fit_of_other_data_is_refused(full, fits):
    with pytest.raises(ValueError, match="does not belong"):
        M.b1(at_origin(full, T0), draws=2, stored=fits["expanding"]["2016Q1"])


def test_stored_fit_that_is_not_the_optimum_is_refused(full, fits, monkeypatch):
    o, good = at_origin(full, T0), fits["expanding"][str(T0)]
    v = [good["v"][0] + 0.5] + good["v"][1:]
    worse = {}

    def spy(fun, x0, **kw):     # read the objective at the worse point through the optimiser call
        worse["nll"] = float(fun(np.array(v)))
        return real(fun, x0, **kw)

    real = M.optimize.minimize
    monkeypatch.setattr(M.optimize, "minimize", spy)
    M.b1(o, draws=2)
    assert worse["nll"] > good["nll"] + M.FIT_TOL
    with pytest.raises(ValueError, match="beats the stored fit"):
        M.b1(o, draws=2, stored={"v": v, "nll": worse["nll"], "opt_success": True})

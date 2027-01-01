"""Stored B1 hyperparameters (forecasts/competition/r1_b1_fits.json, backtest.b1_optimiser)."""
import json
import os
import sys
from pathlib import Path

for _k, _v in {"OPENBLAS_CORETYPE": "Haswell", "OPENBLAS_NUM_THREADS": "1",
               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}.items():
    os.environ.setdefault(_k, _v)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pytest  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from forecasting.competition import backtest as B  # noqa: E402
from forecasting.competition import models as M  # noqa: E402
from forecasting.competition.data import at_origin, full_data  # noqa: E402

T0 = pd.Period("2014Q1", freq="Q")     # expanding origin where the optimiser's report differs by CPU


@pytest.fixture(scope="module")
def full():
    return full_data()


@pytest.fixture(scope="module")
def fits():
    return json.loads(B.B1_FITS.read_text())


def b1(o, draws, stored):
    with B.b1_optimiser(stored=stored):
        return M.b1(o, draws=draws)


def nll_at(o, v, monkeypatch):
    """B1's objective at v, read through its call of the optimiser."""
    seen, real = {}, M.optimize.minimize

    def spy(fun, x0, **kw):
        seen["nll"] = float(fun(np.array(v)))
        return real(fun, x0, **kw)

    with monkeypatch.context() as m:
        m.setattr(M.optimize, "minimize", spy)
        M.b1(o, draws=2)
    return seen["nll"]


def test_every_origin_has_a_stored_fit(full, fits):
    want = [str(T) for T in B.origins(full)]
    assert list(fits["expanding"]) == want and list(fits["rolling"]) == want
    assert fits["libraries"] == B._pinned_versions()


def test_stored_fit_drives_the_forecast(full, fits, monkeypatch):
    """A slightly shifted point, not the optimum any processor finds, sets hyperparameters and paths."""
    o, fit = at_origin(full, T0), fits["expanding"][str(T0)]
    v = [fit["v"][0] + 0.003] + fit["v"][1:]
    shifted = {"v": v, "nll": nll_at(o, v, monkeypatch), "opt_success": not fit["opt_success"]}
    assert abs(shifted["nll"] - fit["nll"]) < B.FIT_TOL
    a, b = b1(o, 50, fit), b1(o, 50, shifted)
    assert np.isclose(b.attrs["hyper"]["lambda"] / a.attrs["hyper"]["lambda"], np.exp(0.003), rtol=1e-9)
    assert b.attrs["opt_success"] != a.attrs["opt_success"]
    assert not np.allclose(a["m_vol"], b["m_vol"], rtol=0, atol=1e-9)


def test_stored_fit_of_other_data_is_refused(full, fits):
    with pytest.raises(ValueError, match="does not belong"):
        b1(at_origin(full, T0), 2, fits["expanding"]["2016Q1"])


def test_stored_fit_that_is_not_the_optimum_is_refused(full, fits, monkeypatch):
    o, fit = at_origin(full, T0), fits["expanding"][str(T0)]
    v = [fit["v"][0] + 0.5] + fit["v"][1:]
    with pytest.raises(ValueError, match="differ by more than"):
        b1(o, 2, {"v": v, "nll": nll_at(o, v, monkeypatch), "opt_success": True})


@pytest.mark.parametrize("spoil, message", [
    (lambda f: f["libraries"].update(numpy="0"), "was fitted with"),
    (lambda f: f["rolling"].pop("2026Q3"), "has no fit for"),
])
def test_run_refuses_stale_fits(fits, tmp_path, monkeypatch, spoil, message):
    bad = json.loads(json.dumps(fits))
    spoil(bad)
    (tmp_path / "f.json").write_text(json.dumps(bad))
    monkeypatch.setattr(B, "B1_FITS", tmp_path / "f.json")
    with pytest.raises(RuntimeError, match=message):
        B.run("rolling")


def test_run_passes_each_window_its_own_fits(full, fits, monkeypatch):
    seen = []

    def fake(full, T, window, b2hist, counts, draws=None, b1_fit=None):
        seen.append(b1_fit == fits[window][str(T)])
        if len(seen) % 3 == 0:
            raise StopIteration
        return {}

    monkeypatch.setattr(B, "origin_forecasts", fake)
    for w in ("expanding", "rolling"):
        with pytest.raises(StopIteration):
            B.run(w)
    assert seen == [True] * 6


def test_origin_forecasts_uses_the_fit(full, fits, monkeypatch):
    """B1 inside the real backtest step gets the stored optimum, and the optimiser is put back."""
    class Seen(Exception):
        pass

    def fake(o, start=None, draws=None):
        raise Seen(M.optimize)

    real = M.optimize
    monkeypatch.setattr(M, "b1", fake)
    for fit, swapped in ((fits["expanding"][str(T0)], True), (None, False)):
        with pytest.raises(Seen) as e:
            B.origin_forecasts(full, T0, "expanding", {"x": {}, "m": {}}, {}, b1_fit=fit)
        assert (e.value.args[0] is not real) == swapped
        assert M.optimize is real


@pytest.mark.parametrize("T", ["2013Q1", "2014Q1"])
def test_stored_fits_come_from_the_plain_fit(full, fits, T):
    """Recording leaves B1 as it is; origins where the first search fails on some processors."""
    start = B._start("rolling", pd.Period(T, freq="Q"))
    o, got = at_origin(full, pd.Period(T, freq="Q"), start), {}
    with B.b1_optimiser(out=got):
        a = M.b1(o, start=start, draws=5)
    b = M.b1(o, start=start, draws=5)
    pd.testing.assert_frame_equal(a, b)
    assert abs(got["nll"] - fits["rolling"][T]["nll"]) < B.FIT_TOL
    assert got["opt_success"] == b.attrs["opt_success"]

"""P2 round (forecasting/price/settings_p2.toml): registration, implied prices, scoring."""
import hashlib
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from forecasting.price import make_hypotheses_p2 as H
from forecasting.price import score_p2 as S

ROOT = Path(__file__).resolve().parents[1]


def test_registered_tests_match_files_and_settings_sha():
    rows = H.tests()
    assert len(rows) == 102
    assert rows[0][0] == "H-1401" and rows[-1][0] == "H-1502"
    assert sum(r[1] == "p2-price" for r in rows) == 66
    assert sum(r[1] == "p2-volume" for r in rows) == 36
    assert not any(c == o for _, _, c, o, _, _ in rows)
    sha = hashlib.sha256(H.SETTINGS.read_bytes()).hexdigest()
    for hid, fam, *_ in rows:
        (f,) = list((ROOT / "hypotheses").glob(f"{hid}-p2-*.md"))
        txt = f.read_text()
        assert f'family = "{fam}"' in txt
        assert re.search(rf"settings_p2\.toml sha256 {sha}", txt)


def test_challenger_files_have_registered_sha():
    shas = H.settings()["challenger_sources"]
    for name, sha in shas.items():
        if name == "source_commit":
            continue
        assert hashlib.sha256((S.CHAL / name).read_bytes()).hexdigest() == sha


def test_implied_price_is_value_minus_volume():
    rows = []
    for side in ("EXP", "IMP"):
        for tgt, v in ((f"FI_{side}_VAL_SA", 10.5), (f"FI_{side}_VOL_SA", 10.2)):
            for step in (1, 2):
                rows.append({"origin": "2020Q1", "model": "X", "step": step, "period": f"2020Q{1 + step}",
                             "target": tgt, "log_forecast": v + 0.01 * step})
    p = S.implied_prices(pd.DataFrame(rows))
    assert set(p["target"]) == {"FI_EXP_PRICE_SA", "FI_IMP_PRICE_SA"}
    assert np.allclose(p["log_forecast"], 0.3)


def test_implied_price_refuses_unmatched_rows():
    d = pd.DataFrame([
        {"origin": "2020Q1", "model": "X", "step": 1, "period": "2020Q2", "target": "FI_EXP_VAL_SA", "log_forecast": 1.0},
        {"origin": "2020Q1", "model": "X", "step": 2, "period": "2020Q3", "target": "FI_EXP_VAL_SA", "log_forecast": 1.0},
        {"origin": "2020Q1", "model": "X", "step": 1, "period": "2020Q2", "target": "FI_EXP_VOL_SA", "log_forecast": 1.0},
    ])
    with pytest.raises(ValueError):
        S.implied_prices(d)


def test_compare_known_answer():
    """Two models, one target, losses constructed by hand: ratio and DM direction."""
    origins = pd.period_range("2010Q1", periods=20, freq="Q")
    rows = []
    for T in origins:
        for m, loss in (("A", 1.0), ("B", 2.0 + 0.1 * (T.quarter % 2))):
            for s in (1, 2):
                rows.append({"origin": T, "model": m, "target": "t", "step": s, "loss": loss})
    sc = pd.DataFrame(rows)
    v = S.compare(sc, "A", "B", "t", [1, 2], origins)
    assert v["n"] == 20
    assert math.isclose(v["ratio"], 1.0 / 2.05)
    assert v["stat"] < 0 and v["p"] < 0.001

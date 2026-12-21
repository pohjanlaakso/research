# Library-version check of the CI recompute mismatches (2026-12-14)

Question: why did GitHub's `verify` job (run https://github.com/pohjanlaakso/research/actions/runs/48957459785)
recompute different C3, combination and `b1_opt_failed` values than the ones recorded here?

Versions: GitHub's job log (pip install step) installed numpy 2.5.5, pandas 3.1.2, scipy 1.18.1,
scikit-learn 1.10.0, statsmodels 0.15.0 on Python 3.12. The recording machine had numpy 2.5.3,
pandas 3.0.5 and Python 3.13 (scipy, scikit-learn and statsmodels the same).

Check: a Python 3.12 virtual environment with GitHub's versions (`pip install -r requirements-dev.txt`
on 2026-12-14) ran `forecasts/competition/r1_expanding.py` on a clean worktree of commit b2ef309.

| result | recorded here | GitHub run 48957459785 | rerun with GitHub's versions |
|---|---|---|---|
| comp.r1.expanding.FI_EXP_VAL_SA.C3.medium.ratio | 1.2167029967532943 | 1.223618837227327 | 1.223618837227327 |
| comp.r1.expanding.settings.b1_opt_failed | 1.0 | 0.0 | 0.0 |

The rerun with GitHub's versions gives GitHub's values exactly, so the mismatches came from the
library versions. Fix: the numerical libraries are pinned in `requirements.txt` and every round-1
figure was recomputed with the pinned versions.

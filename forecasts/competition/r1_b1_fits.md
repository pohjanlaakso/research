# Why the round-one rerun depended on the processor (2027-01-01)

Question: why did `verify` fail on 152 `comp.r1.*` figures in runs
https://github.com/pohjanlaakso/research/actions/runs/52227308535 (main) and
https://github.com/pohjanlaakso/research/actions/runs/52968311919 (both attempts), and pass in
run https://github.com/pohjanlaakso/research/actions/runs/52694168671 (main), with the same
round-one code, data and library versions?

Check: B1 was fitted at every round-one origin with the pinned libraries on a processor with
AVX-512, once as is and once with numpy's AVX-512 code switched off
(`NPY_DISABLE_CPU_FEATURES="X86_V4 AVX512_ICL AVX512_SPR"`).

| `b1_opt_failed` | recorded | failing runs | AVX-512 on | AVX-512 off |
|---|---|---|---|---|
| expanding | 0 | 1 | 0 | 1 |
| rolling | 1 | 0 | 1 | 0 |

So the two sets of figures come from numpy's code path: GitHub's runners have either kind of
processor. The kernel pin (`OPENBLAS_CORETYPE`) covers the matrix library only. B1's marginal
likelihood is flat in some directions: the two fits differ by at most 0.0005 in the objective,
but `mu` can sit elsewhere, and C3's trees and the combination pass that on.

Fix: `r1_b1_fits.json` stores the hyperparameters behind the recorded figures, and the
round-one scripts forecast from them. No recorded figure changes. With AVX-512 on, both scripts
reproduce every recorded figure exactly; with it off, the mismatches fall from 152 to 7, all
`growth_pct` of 2028 or 2029, at most 0.0003 percentage points and 4e-4 relative. Those come from the
posterior draws, which need the inverse of an ill-conditioned matrix, so the recompute
tolerance of the 80 round-one `growth_pct` figures of the models that use those draws rises from 1e-4 to 1e-3, the level
`docs/forecast-methods.md` gives for backtest results and the cap in `scripts/recompute.py`. The rerun still
fits B1 and fails if a stored fit has another objective value on the data, if the fresh
optimum differs from it by more than `FIT_TOL` (`b1_optimiser` in `forecasting/competition/backtest.py`), or if
the libraries differ from those of the stored fits.

What this gives up: the rerun shows that the stored hyperparameters are an optimum, not that
a fresh fit lands on the same ones, and `b1_opt_failed` is read from the stored fits.

The tolerance change is an exception to the rule of 2026-12-14 that model figures recompute to
four decimals (`FIT_RTOL`), and holds only if the pull request that carries it is approved.

`forecasting/competition/models.py` is unchanged: the DSGE's saved posterior is tied to its exact
text (`dsge/meta.py`), so the stored fits enter through the optimiser that the backtest gives B1.

# Round six, stage 1 (backtest, provisional)

Origins 2012Q4-2026Q2, expanding window. Ratio = challenger / B1-CPB-L2 (below 1 = challenger better). Holm-adjusted one-sided DM-HLN p-values.

## r6-mfosv-vs-b1-cpb-l2

| target | group | ratio | p (Holm) | n | win |
|---|---|---|---|---|---|
| export volume | nowcast | 1.032 | 1.000 | 54 | no |
| export volume | short | 1.162 | 1.000 | 51 | no |
| export volume | medium | 1.225 | 1.000 | 43 | no |
| import volume | nowcast | 1.056 | 1.000 | 54 | no |
| import volume | short | 1.029 | 1.000 | 51 | no |
| import volume | medium | 1.134 | 1.000 | 43 | no |
| export price | nowcast | 0.831 | 0.223 | 54 | no |
| export price | short | 0.908 | 1.000 | 51 | no |
| export price | medium | 0.832 | 1.000 | 43 | no |
| import price | nowcast | 0.789 | 0.099 | 54 | no |
| import price | short | 0.971 | 1.000 | 51 | no |
| import price | medium | 0.926 | 1.000 | 43 | no |

## r6-mfosv-crps-vs-b1-cpb-l2

| target | group | ratio | p (Holm) | n | win |
|---|---|---|---|---|---|
| export volume | nowcast | 1.022 | 1.000 | 54 | no |
| export volume | short | 1.126 | 1.000 | 51 | no |
| export volume | medium | 1.243 | 1.000 | 43 | no |
| import volume | nowcast | 1.081 | 1.000 | 54 | no |
| import volume | short | 1.106 | 1.000 | 51 | no |
| import volume | medium | 1.216 | 1.000 | 43 | no |
| export price | nowcast | 0.794 | 0.240 | 54 | no |
| export price | short | 0.860 | 1.000 | 51 | no |
| export price | medium | 0.807 | 1.000 | 43 | no |
| import price | nowcast | 0.758 | 0.156 | 54 | no |
| import price | short | 0.903 | 1.000 | 51 | no |
| import price | medium | 0.884 | 1.000 | 43 | no |

## r6-a1-vs-b1-cpb-l2

| target | group | ratio | p (Holm) | n | win |
|---|---|---|---|---|---|
| export volume | nowcast | 1.024 | 1.000 | 54 | no |
| export volume | short | 1.171 | 1.000 | 51 | no |
| import volume | nowcast | 1.072 | 1.000 | 54 | no |
| import volume | short | 1.102 | 1.000 | 51 | no |
| export price | nowcast | 0.714 | 0.025 | 54 | yes |
| export price | short | 0.917 | 0.911 | 51 | no |
| import price | nowcast | 0.682 | 0.025 | 54 | yes |
| import price | short | 0.936 | 1.000 | 51 | no |

- MF-OSV: 0 wins, worst ratio 1.225, candidate: no
- A1: 2 wins, worst ratio 1.171, candidate: no

## Reported, not decisive

| comparison | target | nowcast | short | medium |
|---|---|---|---|---|
| Q-OSV vs B1-CPB-L2 (expanding) | export volume | 1.026 | 1.077 | 1.124 |
| Q-OSV vs B1-CPB-L2 (expanding) | import volume | 1.025 | 1.089 | 1.162 |
| Q-OSV vs B1-CPB-L2 (expanding) | export price | 1.002 | 1.029 | 0.898 |
| Q-OSV vs B1-CPB-L2 (expanding) | import price | 1.035 | 1.077 | 1.026 |
| MF-OSV vs Q-OSV (expanding) | export volume | 1.005 | 1.079 | 1.090 |
| MF-OSV vs Q-OSV (expanding) | import volume | 1.031 | 0.944 | 0.976 |
| MF-OSV vs Q-OSV (expanding) | export price | 0.830 | 0.882 | 0.927 |
| MF-OSV vs Q-OSV (expanding) | import price | 0.762 | 0.902 | 0.902 |
| MF-OSV-late1 vs B1-CPB-L2 (expanding) | export volume | 1.072 | 1.208 | 1.233 |
| MF-OSV-late1 vs B1-CPB-L2 (expanding) | import volume | 1.045 | 1.063 | 1.213 |
| MF-OSV-late1 vs B1-CPB-L2 (expanding) | export price | 0.813 | 0.943 | 0.862 |
| MF-OSV-late1 vs B1-CPB-L2 (expanding) | import price | 0.789 | 0.977 | 0.954 |
| MF-OSV-late2 vs B1-CPB-L2 (expanding) | export volume | 1.144 | 1.253 | 1.321 |
| MF-OSV-late2 vs B1-CPB-L2 (expanding) | import volume | 1.214 | 1.144 | 1.261 |
| MF-OSV-late2 vs B1-CPB-L2 (expanding) | export price | 0.709 | 0.863 | 0.829 |
| MF-OSV-late2 vs B1-CPB-L2 (expanding) | import price | 0.722 | 0.898 | 0.928 |
| MF-OSV vs B1-CPB-L2 (rolling) | export volume | 1.056 | 1.036 | 1.011 |
| MF-OSV vs B1-CPB-L2 (rolling) | import volume | 1.033 | 0.996 | 1.021 |
| MF-OSV vs B1-CPB-L2 (rolling) | export price | 0.719 | 0.791 | 0.618 |
| MF-OSV vs B1-CPB-L2 (rolling) | import price | 0.719 | 0.851 | 0.711 |
| A1 vs B1-CPB-L2 (rolling) | export volume | 1.156 | 1.515 | 1.256 |
| A1 vs B1-CPB-L2 (rolling) | import volume | 0.995 | 1.934 | n/a |
| A1 vs B1-CPB-L2 (rolling) | export price | 0.657 | 0.834 | 0.707 |
| A1 vs B1-CPB-L2 (rolling) | import price | 0.674 | 0.855 | 0.749 |

## 80% interval coverage (expanding)

| model | target | nowcast | short | medium |
|---|---|---|---|---|
| B1-CPB-L2 | export volume | 0.93 | 0.97 | 1.00 |
| B1-CPB-L2 | import volume | 0.90 | 0.91 | 0.97 |
| B1-CPB-L2 | export price | 0.76 | 0.70 | 0.65 |
| B1-CPB-L2 | import price | 0.69 | 0.72 | 0.71 |
| Q-OSV | export volume | 0.87 | 0.96 | 1.00 |
| Q-OSV | import volume | 0.92 | 0.93 | 1.00 |
| Q-OSV | export price | 0.83 | 0.83 | 0.84 |
| Q-OSV | import price | 0.79 | 0.83 | 0.85 |
| MF-OSV | export volume | 0.89 | 0.97 | 1.00 |
| MF-OSV | import volume | 0.87 | 0.92 | 0.98 |
| MF-OSV | export price | 0.89 | 0.86 | 0.86 |
| MF-OSV | import price | 0.83 | 0.81 | 0.81 |
| A1 | export volume | 0.95 | 0.97 | 1.00 |
| A1 | import volume | 0.89 | 0.87 | 0.98 |
| A1 | export price | 0.88 | 0.72 | 0.69 |
| A1 | import price | 0.84 | 0.69 | 0.69 |

## Sampler diagnostics (smallest effective sample size over origins, 1000 kept draws)

| model | window | lambda | step-1 forecasts |
|---|---|---|---|
| MF-OSV | expanding | 4 | 31 |
| MF-OSV | rolling | 3 | 12 |
| Q-OSV | expanding | 4 | 307 |
| Q-OSV | rolling | 4 | 484 |
| MF-OSV-late1 | expanding | 4 | 15 |
| MF-OSV-late2 | expanding | 3 | 12 |

Round-four ratio rule for MF-OSV (reported): geometric means nowcast 0.920, short 1.013, medium 1.017; worst cell 1.225; accept: no

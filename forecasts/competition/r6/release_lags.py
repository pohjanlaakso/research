"""Release lags of the monthly indicators at the registered forecast cut-off (round-six
design input). Uses forecasting.competition.data exactly as every backtest does: a lag is
the whole months between a series' last observation and its pinned vintage month, minus
one; at origin T a series is observed up to cutoff(T) - 1 - lag. Prints, per series, the
last month observed at the latest origin and how many months of the new quarter T+1
that is. Writes release_lags.txt next to this file."""
from pathlib import Path

import pandas as pd

from forecasting.competition.data import cutoff, full_data

f = full_data()
T = f.q[["x_vol", "m_vol"]].dropna().index.max()
lines = [f"latest quarter of national accounts (origin T): {T}",
         f"cut-off month (T published): {cutoff(T)}", "",
         "series  lag_months  last_month_seen_at_T  months_of_T+1_seen"]
for col in sorted(f.lags):
    seen = cutoff(T) - 1 - f.lags[col]
    new = max(0, (seen - T.asfreq('M', how='end')).n)
    lines.append(f"{col}  {f.lags[col]}  {seen}  {new}")
out = "\n".join(lines) + "\n"
(Path(__file__).with_name("release_lags.txt")).write_text(out)
print(out)

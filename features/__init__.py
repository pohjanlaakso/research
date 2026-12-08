"""Feature engineering: seasonal adjustment, transforms, unit-root report.

    from features import build, seasonal_adjust, unit_root_report

Published seasonally adjusted series are used where the source has one ([OBS]);
our own adjustment (X-13ARIMA-SEATS with SEATS decomposition, STL only as a fallback)
is model output ([MODEL]). See docs/forecasting.md, part 2.
"""
from .seasonal import SAResult, X13Error, seasonal_adjust, stl, x13, x13_binary  # noqa: F401
from .pipeline import (ONE_SIDED, TWO_SIDED, apply, build, load_specs,  # noqa: F401
                       unit_root_report)

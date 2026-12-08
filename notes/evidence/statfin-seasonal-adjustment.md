# Statistics Finland: seasonal adjustment method and software

Backs the choice of X-13ARIMA-SEATS with SEATS decomposition (features/seasonal.py) as
the closest CI-runnable match to Statistics Finland's TRAMO/SEATS in JDemetra+.
Quotes were taken from web-search results in a cloud session that could not open stat.fi
directly; `scripts/check_quotes.py` in CI (which can reach stat.fi) verifies them on the
pages. If it fails, the quote must be corrected from the page, not kept.

Source: https://stat.fi/til/ntp/ntp_2015-12-04_uut_001_en.html
Retrieved: 2026-12-08
> Starting from the data for the third quarter of 2015, a new seasonal adjustment software J-Demetra+ has been adopted in the Quarterly National Accounts.

> The software change does not affect the used seasonal adjustment method.

Source: https://stat.fi/uutinen/statistics-finland-will-start-using-j-demetra-for-seasonal-adjustments
Retrieved: 2026-12-08
> Statistics Finland will continue using the model-based Tramo/Seats method.

Source: https://stat.fi/til/tramo_seats_en.html
Retrieved: 2026-12-08
> The Tramo/Seats method is used for the seasonal adjustment of time series at Statistics Finland.

# Statistics Finland: seasonal adjustment method and software

Backs the choice of X-13ARIMA-SEATS with SEATS decomposition (features/seasonal.py) as
the closest CI-runnable match to Statistics Finland's TRAMO/SEATS in JDemetra+.
Quotes were taken from web-search results: neither the cloud session nor GitHub Actions
could open these stat.fi pages (proxy 403 and HTTP 403), so `scripts/check_quotes.py`
reports them UNREACHABLE (unverified). A person should confirm them on the pages; a quote
that is not there must be corrected from the page, not kept.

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

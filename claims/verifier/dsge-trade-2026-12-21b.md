No failures found.

Reviewed: notes/2026-12-21-trade-dsge.md:19-21 (settings: 53 vars, 16 shocks, 16 obs, 30 estimated, 11 trade, 3000 draws, 200 used, acceptance 0.2204, io_year 2023, horizon 13; README mechanics and 200000/50000/50 thinning give 3000)
Reviewed: notes/2026-12-21-trade-dsge.md:25-38 (all 11 parameters: median, q10, q90 and prior mean match dsge.param.*)
Reviewed: notes/2026-12-21-trade-dsge.md:42-49 (dsge.fevd.*, all 15 values match)
Reviewed: notes/2026-12-21-trade-dsge.md:55-83 (dsge.cross.uncond.*, implied.*, implausibility*, gap.*; all match to the rounding shown)
Reviewed: notes/2026-12-21-trade-dsge.md:87-191 (7 scenario tables x 7 variables x 6 columns; every cell matches dsge.scen.* median, cumulative and first_year q10/q90; the -0.00 and 0.00 cells are values of order 1e-16 or smaller)
Reviewed: notes/2026-12-21-trade-dsge.md:195-202 (interpretation figures all match results.json)
Reviewed: notes/2026-12-21-trade-dsge.md:206-213,229-232 (dsge.calib.rbar = -0.2216 supports the beta = 1 statement; README sections 1, 3, 5, 9 support the other model statements)
Reviewed: notes/2026-12-21-trade-dsge.md:217-225 (all URLs have a saved Source/quote block in notes/evidence/dsge-trade-model.md, and each quote supports the sentence it backs)

Not verifiable from the artifacts, and no number depends on them: the "no MATLAB or Octave" statement (line 213); the competitor price is the CPB export index (line 230); the sample end 2026Q3 (line 21); "at the posterior mode" (line 73).

Checked 7 table families, about 330 figures, 27 citations and the labels: 0 failures.

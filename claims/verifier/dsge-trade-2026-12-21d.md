Only failures are listed, because `scripts/log_claims.py` parses this format. Every claim on the Reviewed lines and not listed here is PASS.

| file:line | claim as written | backing (result id or evidence file) | verdict | why |
|---|---|---|---|---|
| notes/2026-12-21-trade-dsge.md:200 | imports by -0.30 percent through imported intermediates | dsge.scen.fdem_minus1.m.first_year.median; dsge/model.py:117-128 | UNBACKED | -0.30 matches, but the channel does not: imports also include final-demand imports driven by c, inv, g and x. No decomposition is recorded. |
| notes/2026-12-21-trade-dsge.md:208 | instead of pure Calvo pricing, which fitted the data poorly | dsge/README.md section 9 | UNBACKED | No result or output for the pure Calvo fit; the README says that version "is not kept". |
| notes/2026-12-21-trade-dsge.md:209 | A full foreign VAR made the ECB-rate scenario move import prices through lagged correlations | dsge/README.md section 3; dsge/model.py:61-63 | UNBACKED | Only prose and a code comment assert it; I found no result for a full-VAR run. |
| notes/2026-12-21-trade-dsge.md:21 | Bayesian estimation on quarterly data from `2000Q1` to `2026Q3` | dsge/README.md section 5 | UNBACKED | Data gap not disclosed: "the four CPB-based series are missing for 2026Q3 itself". Neither this line nor Data gaps says so. |

Reviewed: notes/2026-12-21-trade-dsge.md:13,15,19-21,25-38,42-49,55-61,65-83,87-191,195-202,206-213,217-225,229-232

- Table figures and prose numbers match `results/results.json` at the rounding shown.
- All 25 cited URLs have a quote in `/workspace/research/notes/evidence/dsge-trade-model.md` that supports the sentence.
- I checked units and transforms against `/workspace/research/dsge/report_2026Q3.py`, not entry by entry, and re-ran no scripts.
- Not a claim failure: line 201 has a comma where a full stop belongs before `[MODEL]` ("first year), [MODEL] The typical").

Claims checked: about 495 table figures, plus the prose figures, statements and 25 citations. Failures: 4 UNBACKED, 0 MISMATCH, 0 MISLABELLED.

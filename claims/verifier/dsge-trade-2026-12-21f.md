| file:line | claim as written | backing (result id or evidence file) | verdict | why |
|---|---|---|---|---|
| notes/2026-12-21-trade-dsge.md:21 | 3000 posterior draws kept (acceptance rate 0.22); bands use 200 of them. | dsge.settings.draws_used; dsge.cross.implausibility.q10 | MISMATCH | Not true of all bands: report_2026Q3.py builds the implausibility band (line 73) from pick[:: NDRAW // 50], which is 50 of the 200 draws. |
| notes/2026-12-21-trade-dsge.md:210 | A full foreign VAR was tried during the build and dropped because its lagged correlations let the ECB-rate scenario move import prices | none (dsge/README.md section 3 only repeats it) | UNBACKED | A model result and its cause, with no artifact. The note itself says "that run is not kept". |
| notes/2026-12-21-trade-dsge.md:213 | Export prices do not affect foreign demand directly; only the relative export price does, through the price elasticity. | dsge/README.md section 3; dsge/analysis.py equilibrium_gaps | MISMATCH | Foreign demand ystar is an exogenous AR(1), so no export price affects it. The relative price px - pcx enters export demand: x_eq = ystar - eta_x (px - pcx). |

Reviewed: notes/2026-12-21-trade-dsge.md:3,13-237

Checked about 580 numeric claims and 25 citations; 3 failures: 2 MISMATCH, 1 UNBACKED, 0 MISLABELLED.

The table and prose figures I compared match the `dsge.*` values in /workspace/research/results/results.json at the rounding shown. Every URL in the note has a saved quote in /workspace/research/notes/evidence/dsge-trade-model.md that supports its sentence. I have read-only tools, so I did not run the scripts or recompute anything from data/raw/. I did not review the claims_log.csv rows separately.

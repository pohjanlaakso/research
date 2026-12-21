| file:line | claim as written | backing (result id or evidence file) | verdict | why |
|---|---|---|---|---|
| notes/2026-12-21-trade-dsge.md:202 | [INTERP] ... the largest z statistic is 2.64 and 1 of the parameters has a value above 2 | dsge.diag.max_abs_z; dsge.diag.n_abs_z_above_2 | MISLABELLED | Values match (2.6449, 1.0), but these model diagnostics appear first here, under [INTERP]; they need [MODEL]. |
| notes/2026-12-21-trade-dsge.md:210 | The foreign block is a set of independent AR(1)s in growth rates | dsge/model.py:15,88-92; dsge/README.md section 3 | MISMATCH | The ECB rate `i` enters as a level, not a growth rate. README: "in differences (rate in levels)". |

Reviewed: notes/2026-12-21-trade-dsge.md:13,15,19-21,25-38,42-49,55-61,65-83,87-191,195-202,206-214,218-226,230-233,237

- Table and prose figures match `results/results.json` at the rounding shown. The 25 cited URLs have supporting quotes in `notes/evidence/dsge-trade-model.md`. I re-ran no scripts and did not review `claims_log.csv` rows.
- Not counted as a failure, line 195: `dsge.cross.implied.ystar_end` = 4.13 log points. When conditioned on the BVAR paths, DSGE foreign demand ends that far above its own forecast, and the note omits this next to "need no unusual trade behaviour".

Claims checked: about 500 table figures, plus prose figures and statements and 25 citations. Failures: 2 (1 MISLABELLED, 1 MISMATCH, 0 UNBACKED).

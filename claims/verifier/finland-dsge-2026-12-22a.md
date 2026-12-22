| file:line | claim as written | backing (result id or evidence file) | verdict | why |
|---|---|---|---|---|
| notes/2026-12-22-finland-dsge.md:21 | Total import content ... from the input-output tables of 2023: 23, 34, 11, 39 | findsge.calib.import_content_* | MISMATCH | Values match, but transform says "scaled to the import share of GDP" (data.py multiplies by `adj`); note omits the scaling |
| notes/2026-12-22-finland-dsge.md:46 | moves Finland's effective rate by 0.52 times as much | findsge.calib.euro_to_finland | UNBACKED | 0.518 matches, but the script also reads PARTNERS_BIS_EER_M, which is missing from the entry's series_id and vintage (meta.SERIES) and from the front matter |
| notes/2026-12-22-finland-dsge.md:89 | The recovery is slow because estimated prices and wages are very sticky | none (no counterfactual in results or output) | MISLABELLED | Causal claim stated as fact under [INTERP] |
| notes/2026-12-22-finland-dsge.md:90 | Foreign shocks explain 78 percent of the uncertainty of exports ... 81 for GDP, 77 for imports | findsge.fevd.{x,y,m}.foreign | MISMATCH | Shares are of the model variable only (`variance_shares`), excluding timing noise v_x, v_m and the GDP discrepancy zd; not the uncertainty of the published series |
| notes/2026-12-22-finland-dsge.md:94 | [MODEL] ... foreign price of imports rose 8.4 percent ... import prices themselves 5.4 percent | findsge.data.pmx_f_first_half, pm_first_half | MISLABELLED | Past data (5.4 is the observed import price; 8.4 a constructed series) sits under [MODEL], with no model named for it |
| notes/2026-12-22-finland-dsge.md:99 | Priors follow Aino 2.0 ... Aino's estimates ... come from overlapping Finnish data | notes/evidence/finland-dsge.md | UNBACKED | No saved quote on Aino's priors or estimation sample |

Reviewed: notes/2026-12-22-finland-dsge.md:1-122

About 210 figures and statements checked (against results.json, output CSVs, code and evidence; scripts not rerun); 6 failures: 2 MISMATCH, 2 UNBACKED, 2 MISLABELLED.

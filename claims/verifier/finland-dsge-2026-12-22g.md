| file:line | claim as written | backing (result id or evidence file) | verdict | why |
|---|---|---|---|---|
| notes/2026-12-22-finland-dsge.md:99 | "...the priors are those of the Bank of Finland's Aino 2.0; the other priors are project choices (`findsge/model.py`)" | findsge/README.md s.5 item 5; notes/evidence/finland-dsge.md | MISMATCH | README says the `sigma_m` prior is centred on Aino's elasticity; `theta_e` prior 0.15 also equals Aino's oil share |
| notes/2026-12-22-finland-dsge.md:114 | "Aino 2.0 ... also estimates very high habit persistence and low pass-through to import prices" | evidence quote "only 23%"; findsge/output/scenarios.csv euro_minus10 pm | MISMATCH | "Also" says this model has low pass-through too; its import price passes roughly 40-50% of the move in the first year, against Aino's 23% |

Reviewed: notes/2026-12-22-finland-dsge.md:1-123

Claims checked: all figures, citations and labelled statements in the note; 2 failures (2 MISMATCH, 0 UNBACKED, 0 MISLABELLED).

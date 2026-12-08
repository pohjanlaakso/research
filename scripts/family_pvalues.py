#!/usr/bin/env python3
"""Holm-adjust the p-values of tested hypotheses within each family.

    python scripts/family_pvalues.py

Multiple-testing rule (Tatu left it to the design default, 2026-12-08): every
registered test is reported, null results included, and p-values are adjusted with
Holm's step-down method within a family (the `family` field of the hypothesis).

Each analysis/H-NNNN*.py must record its main test's p-value as result
`<H-NNNN>.p_value` (kind "model"). This script reruns those scripts, so it works in a
fresh copy of the repo (scripts/recompute.py reruns it that way), reads the p-values
and records `<H-NNNN>.p_holm` (kind "model") with datalayer.record. The decision rule
in the hypothesis decides which of the two the note's verdict uses; by default
`p_holm`.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import check_hypotheses as ch  # noqa: E402

PRODUCED_BY = "scripts/family_pvalues.py"


def holm(pvalues: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values (monotone, capped at 1)."""
    items = sorted(pvalues.items(), key=lambda kv: (kv[1], kv[0]))
    m, running, out = len(items), 0.0, {}
    for i, (k, p) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def main() -> int:
    from datalayer import record

    hyps, _, errs = ch.load_all(ROOT)
    if errs:
        print("\n".join(errs), file=sys.stderr)
        return 1
    analyses = ch.analysis_files(ROOT)
    families: dict[str, list[str]] = {}
    for hid, h in hyps.items():
        if hid in analyses and h.get("status") != "withdrawn":
            families.setdefault(h["family"], []).append(hid)
    for files in (analyses[h] for ids in families.values() for h in ids):
        for f in files:
            subprocess.run([sys.executable, str(ROOT / f)], cwd=ROOT, check=True)
    res_path = ROOT / "results" / "results.json"
    results = json.loads(res_path.read_text(encoding="utf-8")).get("results", {}) \
        if res_path.exists() else {}
    n = 0
    for fam, ids in sorted(families.items()):
        pv = {h: results[f"{h}.p_value"]["value"] for h in ids if f"{h}.p_value" in results}
        missing = sorted(set(ids) - set(pv))
        if missing:
            print(f"family {fam}: no <id>.p_value result for {missing}", file=sys.stderr)
            return 1
        for hid, adj in holm(pv).items():
            record(f"{hid}.p_holm", adj, series_id=hyps[hid]["series"], kind="model",
                   transform=f"Holm-adjusted p-value within family '{fam}' ({len(pv)} tests)",
                   period=hyps[hid]["sample"], units="probability", produced_by=PRODUCED_BY)
            n += 1
    print(f"family_pvalues: {len(families)} families, {n} adjusted p-values")
    return 0


if __name__ == "__main__":
    sys.exit(main())

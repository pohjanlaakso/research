"""Documented literature search for the trade DSGE (protocol: dsge/literature/protocol.md).

Runs each query once against the OpenAlex works API (relevance order), keeps the top
N results per query, de-duplicates by OpenAlex id and writes candidates.json with the
verbatim abstract (rebuilt from OpenAlex's inverted index). Screening decisions are
made by hand in screening.csv; this script only gathers candidates.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOP_N = 25
QUERIES = {
    "D01": "small open economy DSGE model estimated exports imports",
    "D02": "open economy DSGE imported intermediate inputs",
    "D03": "incomplete exchange rate pass-through import prices DSGE",
    "D04": "export pricing producer currency local currency pricing DSGE",
    "D05": "DSGE monetary union small member country trade",
    "D06": "transmission of foreign shocks small open economy structural model",
    "D07": "two-sector tradable non-tradable small open economy model estimated",
    "D08": "trade elasticities import intensity adjusted demand",
    "D09": "DSGE model forecasting compared with Bayesian VAR",
    "D10": "conditional forecasts scenario analysis DSGE model",
    "D11": "semi-structural model forecasting policy analysis open economy",
    "D12": "Finland DSGE model",
}


def abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    pos = {p: w for w, ps in inv.items() for p in ps}
    return " ".join(pos[i] for i in sorted(pos))


def main() -> None:
    out: dict[str, dict] = {}
    for qid, q in QUERIES.items():
        url = ("https://api.openalex.org/works?" + urllib.parse.urlencode({
            "search": q, "per-page": TOP_N,
            "select": "id,display_name,publication_year,doi,cited_by_count,"
                      "abstract_inverted_index,primary_location,type"}))
        with urllib.request.urlopen(url, timeout=60) as r:
            res = json.load(r)["results"]
        for rank, w in enumerate(res, 1):
            rec = out.setdefault(w["id"], {
                "openalex": w["id"], "title": w["display_name"], "year": w["publication_year"],
                "doi": w["doi"], "cited_by": w["cited_by_count"], "type": w["type"],
                "venue": ((w.get("primary_location") or {}).get("source") or {}).get("display_name"),
                "abstract": abstract(w.get("abstract_inverted_index")), "found_by": []})
            rec["found_by"].append(f"{qid}#{rank}")
        time.sleep(1)
    (HERE / "candidates.json").write_text(json.dumps(
        {"retrieved": time.strftime("%Y-%m-%d"), "queries": QUERIES, "top_n": TOP_N,
         "candidates": list(out.values())}, indent=1, ensure_ascii=False))
    print(len(out), "unique candidates", file=sys.stderr)


if __name__ == "__main__":
    main()

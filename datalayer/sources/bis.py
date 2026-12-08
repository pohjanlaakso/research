"""Bank for International Settlements (BIS): effective exchange rates and their weights. No key.

Two kinds of request:

request.kind = "sdmx" (default): BIS SDMX REST API v1, SDMX-CSV.
    request.flow = dataflow id, e.g. "WS_EER";
    request.key  = SDMX key, "." between dimensions, "+" between codes, empty = all.
    WS_EER dimensions (from the dataflow structure, live-smoke probe 2026-12-08):
    FREQ (D, M), EER_TYPE (N nominal, R real), EER_BASKET (B broad, 64 economies;
    N narrow, 27 economies), REF_AREA (ISO 2-letter, XM = euro area).
    UNIT_MEASURE 882 = "Index, 2020 = 100" (codelist CL_BIS_UNIT).

request.kind = "weights": a BIS EER weighting-matrix workbook (weightsb.xlsx broad,
    weightsn.xlsx narrow). One sheet per trade period ("2020_2022"); row 6 holds the
    partner codes ("Weight on:"), each later row is one economy ("In the EER for:",
    name in column A, code in column B), cells are weights in per cent. parse() gives
    one row per cell: period = the sheet's trade period, eer_for, weight_on.
    The "Total" column is skipped.
"""
from __future__ import annotations

import io

from . import Request, sdmxcsv

BASE = "https://stats.bis.org/api/v1/"
EXT = "csv"


def build(series) -> Request:
    r = series.request
    if r.get("kind") == "weights":
        return Request("GET", r["url"])
    return Request("GET", f"{BASE}data/{r['flow']}/{r.get('key') or 'all'}/all",
                   params={"format": "csv", **r.get("params", {})})


def parse_weights(content: bytes) -> list[dict]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        ws.reset_dimensions()
        rows = [tuple(r) for r in ws.iter_rows(values_only=True)]
        head = next((i for i, r in enumerate(rows[:20])
                     if r and isinstance(r[0], str) and r[0].strip().startswith("In the EER for")),
                    None)
        if head is None:
            continue
        codes = {j: str(c).strip() for j, c in enumerate(rows[head])
                 if j >= 2 and isinstance(c, str) and c.strip() and c.strip() != "Total"}
        for r in rows[head + 1:]:
            if len(r) < 2 or not isinstance(r[1], str) or not r[1].strip():
                continue
            for j, partner in codes.items():
                v = r[j] if j < len(r) else None
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    out.append({"period": ws.title, "value": float(v), "eer_for": r[1].strip(),
                                "eer_for_name": str(r[0]).strip(), "weight_on": partner})
    return out


def ext(content: bytes) -> str:
    if content.startswith(b"PK"):
        return "xlsx"
    return "xml" if content.lstrip()[:1] == b"<" else EXT


def parse(content: bytes):
    if content.startswith(b"PK"):
        return parse_weights(content)
    return sdmxcsv.parse(content)


def source_vintage(content: bytes):
    return None  # neither payload carries a release date; the retrieval date is the vintage

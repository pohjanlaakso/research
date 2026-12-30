"""Download and read official statistics: one fetcher and one parser per kind of source.

A source is (kind, request); a script lists the ones it needs in its own SOURCES. This file
is the same in quarterly/ and quarterly_dsge/ (a test in the research repository checks it).
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import re
import sys
import time
import zipfile
from functools import lru_cache
from itertools import product
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd

STATFIN = "https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/"                   # Statistics Finland PxWeb API
TULLI = "https://uljas.tulli.fi/uljas/graph/api.aspx"                        # Finnish Customs Uljas API
CPB = "https://www.cpb.nl/en"                                                # CPB World Trade Monitor
UNIDO = "https://stat.unido.org/"                                            # UNIDO statistics portal API
BIS_EER = "https://stats.bis.org/api/v1/data/WS_EER/"                        # BIS effective exchange rates
BIS_BULK = "https://data.bis.org/static/bulk/WS_EER_csv_flat.zip"            # the same data as one file (all countries)
BIS_WEIGHTS = "https://www.bis.org/statistics/eer/weightsb.xlsx"             # BIS broad trade weights
EUROSTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"   # Eurostat API



# ============================================================================ downloading
USER_AGENT = "quarterly-trade-forecast/1 (python-requests)"


def download_all(sources: dict, folder: Path, optional=()) -> None:
    """Download every series in `sources` into `folder` as <ID>.<ext>, and write
    manifest.json: URL, time of download, data vintage and sha256 of each file.
    Stops if a series fails: a forecast is never made with a missing series. A failed series
    named in `optional` is reported and left out."""
    folder.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for sid, (kind, request) in sources.items():
        try:
            url, content, vintage = FETCHERS[kind](request)
        except Exception as e:  # noqa: BLE001 - report the reason as it is
            reason = f"Could not download {sid} ({kind}): {type(e).__name__}: {e}"
            if sid not in optional:
                sys.exit(reason + "\nNothing was prepared. Fix the connection or the source and run again.")
            print("  " + reason[:300] + "\n  Not needed by every model: going on without it.")
            continue
        ext = "xlsx" if content.startswith(b"PK") else ("csv" if kind == "bis_csv" else "json")
        (folder / f"{sid}.{ext}").write_bytes(content)
        now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        manifest[sid] = {"url": url, "retrieved_utc": now.isoformat(), "file": f"{sid}.{ext}",
                         "vintage": vintage or now.date().isoformat(),
                         "vintage_is": "release date stated by the source" if vintage else "download date",
                         "sha256": hashlib.sha256(content).hexdigest()}
        print(f"  downloaded {sid:<24} {len(content):>9,} bytes  vintage {manifest[sid]['vintage']}")
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def read_downloads(sources: dict, folder: Path, optional=()) -> tuple[dict, dict]:
    """Every saved file parsed into a table (period, value, and the source's own
    dimension columns), checked against the sha256 in manifest.json. Only a series named
    in `optional` may be absent or unreadable."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    raw = {}
    for sid, (kind, _) in sources.items():
        if sid not in manifest:
            if sid in optional:
                continue
            sys.exit(f"{folder} has no {sid} (manifest.json)")
        content = (folder / manifest[sid]["file"]).read_bytes()
        if hashlib.sha256(content).hexdigest() != manifest[sid]["sha256"]:
            sys.exit(f"{folder / manifest[sid]['file']} differs from the file that was downloaded (sha256)")
        try:
            df = pd.DataFrame(PARSERS[kind](content))
            if df.empty:
                raise ValueError("no observations in the file")
        except Exception as e:              # e.g. an error page sent with HTTP 200
            if sid not in optional:
                raise
            print(f"  {sid} could not be read ({type(e).__name__}: {e}): treated as missing")
            continue
        raw[sid] = df.dropna(subset=["period"]).sort_values("period").reset_index(drop=True)
    return raw, manifest


def http(method: str, url: str, **kwargs):
    """One HTTP request, retried on network errors and busy servers; fails on anything
    but HTTP 200."""
    import requests
    headers = {"User-Agent": USER_AGENT, **kwargs.pop("headers", {})}
    for attempt in range(3):
        try:
            r = requests.request(method, url, headers=headers, timeout=60, **kwargs)
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt * 2)
            continue
        if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            time.sleep(2 ** attempt * 2)
            continue
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code} from {r.url}: {r.text[:300]!r}")
        return r


def iso_date(text) -> str | None:
    m = re.search(r"\d{4}-\d{2}-\d{2}", str(text or ""))
    return m.group(0) if m else None


def fetch_statfin(r):
    """POST a PxWeb query; the answer is JSON-stat 2.0 with an "updated" date."""
    url = STATFIN + r["path"]
    resp = http("POST", url, json={"query": r["query"], "response": {"format": "json-stat2"}})
    return url, resp.content, iso_date(json.loads(resp.content).get("updated"))


def fetch_tulli(r):
    """Customs states its update time as "25.11.2026 8.09.35"; like the research data
    layer, the download date is used as the vintage."""
    resp = http("GET", TULLI, params=r)
    return resp.url, resp.content, None


def fetch_cpb(r):
    """The World Trade Monitor spreadsheet changes name with every release: open the
    CPB page, follow the first link to the trade monitor, then the first .xlsx link."""
    resp = http("GET", r["page"])
    for pattern in r["hops"]:
        if resp.content.startswith(b"PK"):          # already the spreadsheet
            break
        html = resp.content.decode("utf-8", "replace")
        hrefs = [urljoin(resp.url, h.replace("&amp;", "&"))
                 for h in re.findall(r'href=["\']([^"\']+)["\']', html, re.I)]
        found = [h for h in hrefs if re.search(pattern, h, re.I)]
        if not found:
            raise RuntimeError(f"no link matching {pattern!r} on {resp.url}")
        resp = http("GET", found[0])
    if not resp.content.startswith(b"PK"):
        raise RuntimeError(f"expected the spreadsheet, got a page from {resp.url}")
    return resp.url, resp.content, None


def fetch_unido(r):
    """Ask the dataset for its list of months, then POST for all of them at once."""
    meta = json.loads(http("GET", UNIDO + "portal/dataset/getDataset/" + r["dataset"],
                           headers={"Accept": "application/json"}).content)
    months = [p for p in meta.get("periods", []) if re.match(r"^\d{4} M\d{2}$", str(p))]
    body = {"datasetId": meta.get("id"), "countryCode": r["countryCode"], "variableCode": r["variableCode"],
            "activityCodes": r["activityCodes"], "periods": months, "fullPrecision": True}
    url = UNIDO + "portal/dataset/getData"
    resp = http("POST", url, json=body, headers={"Accept": "application/json", "Content-Type": "application/json"})
    data = json.loads(resp.content)
    stated = next((data[k] for k in ("dat_ins", "lastUpdate", "updated", "dateUpdated")
                   if isinstance(data, dict) and data.get(k)), None)
    return url, resp.content, iso_date(stated)


def fetch_plain(r):
    resp = http("GET", r["url"], params=r.get("params"))
    return resp.url, resp.content, None


def fetch_bis_csv(r):
    """BIS exchange rates from the data service. If it does not answer with data, the same
    series are taken from the file BIS publishes for bulk download."""
    try:
        resp = http("GET", r["url"], params=r.get("params"))
        if not parse_bis_csv(resp.content):
            raise RuntimeError(f"no data in the answer from {resp.url}")
        return resp.url, resp.content, None
    except Exception as e:  # noqa: BLE001 - whatever the reason, try the bulk file
        print(f"  The BIS data service failed ({str(e)[:80]}...)\n  Using the BIS bulk file instead: {BIS_BULK}")
        failure = e
    key = r["url"].removeprefix(BIS_EER).split("/")[0]            # e.g. M.N+R.B+N.FI
    try:
        return BIS_BULK, bis_bulk_extract(_bis_bulk_file(), key), None
    except Exception as e:
        raise RuntimeError(f"BIS data service: {str(failure)[:150]}; BIS bulk file: {type(e).__name__}: {e}") from e


@lru_cache(maxsize=1)
def _bis_bulk_file() -> bytes:
    """The zip file (about 7 MB), downloaded once per run."""
    return http("GET", BIS_BULK).content


def bis_bulk_extract(content: bytes, key: str) -> bytes:
    """The rows of the bulk file that the data service would give for `key` (codes per
    dimension, "+" between codes), as CSV with the service's column names. The file writes
    "CODE: label" in headers and cells ("REF_AREA:Reference area", "FI: Finland"); only the
    codes are kept. Observations are copied as they are. Like the service, it leaves out a
    combination BIS does not publish (China has no narrow basket), but it fails if any code
    of the key is not found at all."""
    dims = ["FREQ", "EER_TYPE", "EER_BASKET", "REF_AREA"]
    codes = [part.split("+") for part in key.split(".")]
    wanted = set(product(*codes))
    out, found = io.StringIO(), set()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(dims + ["TIME_PERIOD", "OBS_VALUE"])
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        (name,) = z.namelist()
        with z.open(name) as f:
            rows = csv.reader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))
            header = [h.split(":")[0].strip() for h in next(rows)]
            at = [header.index(d) for d in dims]
            period, value = header.index("TIME_PERIOD"), header.index("OBS_VALUE")
            for row in rows:
                series = tuple(row[i].split(":")[0].strip() for i in at)
                if series in wanted and row[period]:       # rows without a period only describe a series
                    writer.writerow([*series, row[period], row[value]])
                    found.add(series)
    absent = [f"{d} {c}" for i, d in enumerate(dims) for c in codes[i] if c not in {s[i] for s in found}]
    if absent:
        raise RuntimeError("not in the file: " + ", ".join(absent))
    if found != wanted:
        print("  Not published by BIS, left out: " + ", ".join(sorted(".".join(s) for s in wanted - found)))
    return out.getvalue().encode()


def fetch_eurostat(r):
    resp = http("GET", EUROSTAT + r["dataset"], params=r["params"])
    return resp.url, resp.content, iso_date(json.loads(resp.content).get("updated"))


FETCHERS = {"statfin": fetch_statfin, "tulli": fetch_tulli, "cpb": fetch_cpb, "unido": fetch_unido,
            "bis_csv": fetch_bis_csv, "bis_weights": fetch_plain, "eurostat": fetch_eurostat}


# ============================================================================ reading the files
def parse_jsonstat(content: bytes) -> list[dict]:
    """JSON-stat 2.0: one row per cell, with the time dimension as "period"."""
    ds = json.loads(content) if isinstance(content, bytes) else content
    ids = ds["id"]
    codes = []
    for d in ids:
        index = ds["dimension"][d]["category"]["index"]
        codes.append(index if isinstance(index, list) else sorted(index, key=index.get))
    role = (ds.get("role") or {}).get("time")
    time_dim = role[0] if role else ("time" if "time" in ids else None)
    values = ds["value"]
    rows = []
    for flat, combo in enumerate(product(*codes)):
        v = values.get(str(flat)) if isinstance(values, dict) else values[flat]
        if v is None:
            continue
        dims = dict(zip(ids, combo))
        rows.append({"period": dims.pop(time_dim) if time_dim else None, "value": float(v), **dims})
    return rows


PERIOD = re.compile(r"^\d{4}(\d{2}|[QM]\d{1,2}|-\d{2})?$")


def parse_tulli(content: bytes) -> list[dict]:
    """Customs answers in JSON-stat 1.x ({"dataset": ...} with dimension.id/size):
    reshape to JSON-stat 2.0, finding the time dimension if it is not marked."""
    data = json.loads(content)
    if "dimension" in data:                      # a dataset at the top level
        ds = dict(data)
    elif "dataset" in data:
        ds = data["dataset"]
    else:                                         # a bundle {"<name>": dataset}
        ds = next(v for v in data.values() if isinstance(v, dict) and "dimension" in v)
    dim = ds["dimension"]
    if "id" in dim:
        ds = {**ds, "id": dim["id"], "size": dim["size"], "role": dim.get("role") or ds.get("role"),
              "dimension": {k: v for k, v in dim.items() if k not in ("id", "size", "role")}}
    for d in ds["id"]:
        cat = ds["dimension"][d].setdefault("category", {})
        if "index" not in cat:
            cat["index"] = list((cat.get("label") or {"": ""}).keys())
    if not (ds.get("role") or {}).get("time"):
        def cats(d):
            idx = ds["dimension"][d]["category"]["index"]
            return list(idx)
        guess = [d for d in ds["id"] if cats(d) and all(PERIOD.match(str(c)) for c in cats(d))]
        guess += [d for d in ds["id"] if any(h in d.lower() for h in ("time", "aika", "period", "month"))]
        if guess:
            ds["role"] = {**(ds.get("role") or {}), "time": [guess[0]]}
    return parse_jsonstat(ds)


def _excel_rows(content: bytes):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    for ws in wb.worksheets:
        ws.reset_dimensions()          # the stored dimension can hide every row
        yield ws.title, [tuple(r) for r in ws.iter_rows(values_only=True)]


def parse_cpb(content: bytes) -> list[dict]:
    """In every sheet the row with the most month headers (2024m01 or a date) is the
    header; every row below with a CPB series code (e.g. tgz_w1_qnmi_sn) is a series."""
    code_rx = re.compile(r"^[a-z]{3}_[a-z0-9]{2}_[a-z]{4}_[a-z]{2}$")
    month_rx = re.compile(r"^\s*(\d{4})\s*[mM-]\s*(\d{1,2})\s*$")

    def month(h):
        if hasattr(h, "year") and hasattr(h, "month"):
            return f"{h.year:04d}-{h.month:02d}"
        m = month_rx.match(str(h)) if h is not None else None
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}" if m else None

    out = []
    for sheet, table in _excel_rows(content):
        header, cols = None, {}
        for i, row in enumerate(table[:60]):
            found = {j: p for j, c in enumerate(row) if (p := month(c))}
            if len(found) > len(cols):
                header, cols = i, found
        if header is None:
            continue
        first = min(cols)
        for row in table[header + 1:]:
            text = [str(c).strip() for c in row[:first] if isinstance(c, str) and c.strip()]
            code = next((t for t in text if code_rx.match(t)), "")
            label = " | ".join(t for t in text if t != code)
            if not (label or code):
                continue
            for j, p in cols.items():
                v = row[j] if j < len(row) else None
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    out.append({"period": p, "value": float(v), "sheet": sheet, "code": code, "label": label})
    return out


def parse_unido(content: bytes) -> list[dict]:
    """{"data": [{"p": "2005 M01", "a": "C", "v": 98.1}, ...]}: period, activity, value."""
    return [{"period": str(d["p"]), "value": float(d["v"]), "a": d["a"]}
            for d in json.loads(content)["data"] if d.get("v") is not None]


def parse_bis_csv(content: bytes) -> list[dict]:
    rows = []
    for r in csv.DictReader(io.StringIO(content.decode("utf-8-sig"))):
        if r.get("OBS_VALUE", "") in ("", "NaN", None):
            continue
        rows.append({"period": r["TIME_PERIOD"], "value": float(r["OBS_VALUE"]),
                     **{k: v for k, v in r.items() if k not in ("TIME_PERIOD", "OBS_VALUE")}})
    return rows


def parse_bis_weights(content: bytes) -> list[dict]:
    """One sheet per trade period ("2020_2022"); under the "In the EER for" row each row
    is an economy (name, code) and each column a partner ("Weight on"), in per cent."""
    out = []
    for period, rows in _excel_rows(content):
        head = next((i for i, r in enumerate(rows[:20])
                     if r and isinstance(r[0], str) and r[0].strip().startswith("In the EER for")), None)
        if head is None:
            continue
        partners = {j: str(c).strip() for j, c in enumerate(rows[head])
                    if j >= 2 and isinstance(c, str) and c.strip() and c.strip() != "Total"}
        for r in rows[head + 1:]:
            if len(r) < 2 or not isinstance(r[1], str) or not r[1].strip():
                continue
            for j, partner in partners.items():
                v = r[j] if j < len(r) else None
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    out.append({"period": period, "value": float(v), "eer_for": r[1].strip(),
                                "eer_for_name": str(r[0]).strip(), "weight_on": partner})
    return out


PARSERS = {"statfin": parse_jsonstat, "tulli": parse_tulli, "cpb": parse_cpb, "unido": parse_unido,
           "bis_csv": parse_bis_csv, "bis_weights": parse_bis_weights, "eurostat": parse_jsonstat}

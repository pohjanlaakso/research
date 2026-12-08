#!/usr/bin/env python3
"""TEMPORARY discovery probe (removed before the PR). Prints structure only:
status, content type, size, dimension/sheet names and codes, links. No values."""
import io, json, re, sys, zipfile
import requests

UA = {"User-Agent": "research-datalayer/1 (python-requests)"}
ES = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
PX = "https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/"
BIS1 = "https://stats.bis.org/api/v1/"
BIS2 = "https://stats.bis.org/api/v2/"

PROBES = [
    ("bis_page", "https://data.bis.org/topics/EER", "html", r"api|csv|bulk|WS_EER|download"),
    ("bis_v1_flow", BIS1 + "dataflow/BIS/WS_EER/latest?references=all&detail=full", "xmlcodes", ""),
    ("bis_v1_csv", BIS1 + "data/WS_EER/M.N.B.FI/all?format=csv", "csv", ""),
    ("bis_v1_csv2", BIS1 + "data/BIS,WS_EER,1.0/M.N.B.FI?format=csv", "csv", ""),
    ("bis_v2_csv", BIS2 + "data/dataflow/BIS/WS_EER/1.0/M.N.B.FI?format=csv", "csv", ""),
    ("bis_v1_all_fi", BIS1 + "data/WS_EER/..../all?format=csv&startPeriod=2024-01&detail=serieskeysonly", "csv", ""),
    ("bis_bulk", "https://data.bis.org/static/bulk/WS_EER_csv_flat.zip", "zip", ""),
    ("bis_wn", "https://www.bis.org/statistics/eer/weightsn.xlsx", "xlsx", ""),
    ("bis_wb", "https://www.bis.org/statistics/eer/weightsb.xlsx", "xlsx", ""),
    ("isl_page", "https://www.isl.org/en/services/rwiisl-container-throughput-index", "html",
     r"\.(xlsx?|csv|pdf)|container|throughput|index|download|press"),
    ("es_toc", "https://ec.europa.eu/eurostat/api/dissemination/catalogue/toc/txt?lang=en", "toc", r"naio_10"),
    ("es_cp1700", ES + "naio_10_cp1700?format=JSON&lang=EN&geo=FI&time=2020&unit=MIO_EUR", "jsonstat", ""),
    ("es_cp1750", ES + "naio_10_cp1750?format=JSON&lang=EN&geo=FI&time=2020&unit=MIO_EUR", "jsonstat", ""),
    ("es_cp15", ES + "naio_10_cp15?format=JSON&lang=EN&geo=FI&time=2020&unit=MIO_EUR", "jsonstat", ""),
    ("es_cp16", ES + "naio_10_cp16?format=JSON&lang=EN&geo=FI&time=2020&unit=MIO_EUR", "jsonstat", ""),
    ("es_cp1630", ES + "naio_10_cp1630?format=JSON&lang=EN&geo=FI&time=2020&unit=MIO_EUR", "jsonstat", ""),
    ("es_cp1610", ES + "naio_10_cp1610?format=JSON&lang=EN&geo=FI&time=2020&unit=MIO_EUR", "jsonstat", ""),
    ("px_root", PX, "pxlist", r"input|supply|output|national accounts|kansantal"),
]


def show(name, url, kind, pat):
    print(f"\n=== {name}: {url}")
    try:
        r = requests.get(url, headers=UA, timeout=90)
    except Exception as e:  # noqa: BLE001
        print(f"  UNREACHABLE {type(e).__name__}: {e}")
        return None
    c = r.content
    print(f"  HTTP {r.status_code} type={r.headers.get('content-type')} bytes={len(c)} final={r.url}")
    print(f"  last-modified={r.headers.get('last-modified')}")
    if r.status_code != 200:
        print("  body:", c[:300])
        return None
    try:
        if kind == "html":
            html = c.decode("utf-8", "replace")
            t = re.search(r"<title>(.*?)</title>", html, re.S)
            print("  title:", t.group(1).strip() if t else None)
            hrefs = sorted(set(re.findall(r'href=["\']([^"\']+)["\']', html)))
            for h in hrefs:
                if re.search(pat, h, re.I):
                    print("  link:", h)
        elif kind == "xmlcodes":
            t = c.decode("utf-8", "replace")
            for m in re.finditer(r'<(?:\w+:)?Codelist\b[^>]*id="([^"]+)"(.*?)</(?:\w+:)?Codelist>', t, re.S):
                codes = re.findall(r'<(?:\w+:)?Code\b[^>]*id="([^"]+)"[^>]*>\s*<(?:\w+:)?Name[^>]*>([^<]*)', m.group(2))
                print(f"  codelist {m.group(1)}: {len(codes)} codes")
                for k, v in codes[:80]:
                    print(f"     {k} = {v}")
            for d in re.findall(r'<(?:\w+:)?Dimension\b[^>]*id="([^"]+)"', t):
                print("  dimension:", d)
            for a in re.findall(r'<(?:\w+:)?Attribute\b[^>]*id="([^"]+)"', t):
                print("  attribute:", a)
        elif kind == "csv":
            lines = c.decode("utf-8-sig", "replace").splitlines()
            print(f"  {len(lines)} lines; header: {lines[0][:400] if lines else ''}")
            if lines:
                hdr = lines[0].split(",")
                import csv
                rows = list(csv.reader(lines[1:]))
                for i, h in enumerate(hdr):
                    if h in ("OBS_VALUE", "TIME_PERIOD", "obs_value"):
                        continue
                    vals = sorted({row[i] for row in rows if i < len(row)})
                    print(f"  col {h}: {len(vals)} distinct: {vals[:30]}")
                tp = [row[hdr.index('TIME_PERIOD')] for row in rows if 'TIME_PERIOD' in hdr and len(row) > hdr.index('TIME_PERIOD')]
                if tp:
                    print(f"  periods {min(tp)}..{max(tp)}")
        elif kind == "zip":
            z = zipfile.ZipFile(io.BytesIO(c))
            for i in z.infolist():
                print(f"  member {i.filename} {i.file_size} bytes")
                with z.open(i) as f:
                    print("   header:", f.readline()[:500])
        elif kind == "xlsx":
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(c), read_only=True, data_only=True)
            print("  sheets:", wb.sheetnames)
            for ws in wb.worksheets[:6]:
                ws.reset_dimensions()
                rows = list(ws.iter_rows(values_only=True))
                print(f"  sheet {ws.title!r}: {len(rows)} rows, max cols {max((len(r) for r in rows), default=0)}")
                for row in rows[:6]:
                    print("    ", [x if isinstance(x, str) else type(x).__name__ for x in row[:14]])
                labels = [row[0] for row in rows[6:] if row and isinstance(row[0], str)]
                print(f"    first-column labels ({len(labels)}): {labels[:70]}")
        elif kind == "toc":
            for line in c.decode("utf-8", "replace").splitlines():
                if re.search(pat, line):
                    print("  ", line.strip()[:220])
        elif kind == "jsonstat":
            ds = json.loads(c)
            print("  updated:", ds.get("updated"), " label:", ds.get("label"))
            print("  size:", ds.get("size"), " n values:", len(ds.get("value") or {}))
            for d in ds["id"]:
                cat = ds["dimension"][d]["category"]
                idx = cat["index"]
                codes = idx if isinstance(idx, list) else sorted(idx, key=idx.get)
                lab = cat.get("label", {})
                print(f"  dim {d}: {len(codes)}")
                for k in codes[:120]:
                    print(f"     {k} = {lab.get(k, '')[:70]}")
        elif kind == "pxlist":
            return json.loads(c)
    except Exception as e:  # noqa: BLE001
        print(f"  could not read: {type(e).__name__}: {e}")
    return None


def walk_px(prefix, items, pat, depth=0):
    for it in items:
        if re.search(pat, it.get("text", ""), re.I) or depth > 0:
            print(f"  {'  '*depth}{it.get('type')} {prefix}{it.get('id')}  {it.get('text')}")
            if it.get("type") == "l" and depth < 2:
                try:
                    sub = requests.get(PX + prefix + it["id"] + "/", headers=UA, timeout=60).json()
                    walk_px(prefix + it["id"] + "/", sub, pat, depth + 1)
                except Exception as e:  # noqa: BLE001
                    print("   err", e)


def px_meta(path):
    print(f"\n=== px meta {path}")
    r = requests.get(PX + path, headers=UA, timeout=60)
    print("  HTTP", r.status_code)
    if r.status_code != 200:
        return
    d = r.json()
    print("  title:", d.get("title"))
    for v in d.get("variables", []):
        print(f"  var {v['code']} ({v['text']}): {len(v['values'])} values, time={v.get('time')}")
        for k, t in list(zip(v["values"], v["valueTexts"]))[:90]:
            print(f"     {k} = {t[:70]}")


if __name__ == "__main__":
    for p in PROBES:
        out = show(*p)
        if p[0] == "px_root" and out:
            walk_px("", out, p[3])
    for path in sys.argv[1:]:
        px_meta(path)

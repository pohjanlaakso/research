"""Throwaway probe (removed before the PR): StatFin 12gs + NY Fed GSCPI file."""
import io, re, requests
H = {"User-Agent": "research-datalayer-probe"}
r = requests.get("https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/tpulk/12gs.px", headers=H, timeout=60)
print("META 12gs", r.status_code)
if r.ok:
    for v in r.json().get("variables", []):
        print("  VAR", v["code"], "|", v["text"], len(v["values"]), v.get("time"))
        vals = list(zip(v["values"], v["valueTexts"]))
        for c, x in (vals if len(vals) < 60 else vals[:3] + vals[-3:]):
            print("     ", c, "|", x)
    q = {"query": [{"code": v["code"], "selection": {"filter": "item", "values": v["values"][-2:] if v.get("time") else v["values"]}}
                   for v in r.json()["variables"]], "response": {"format": "json-stat2"}}
    p = requests.post("https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/tpulk/12gs.px", json=q, headers=H, timeout=60)
    print("POST 12gs last 2 quarters", p.status_code, p.text[:3000] if p.ok else p.text[:300])
for lang in ("en",):
    r = requests.get("https://www.newyorkfed.org/research/policy/gscpi", headers=H, timeout=60)
    print("PAGE", r.status_code, sorted(set(re.findall(r'href="([^"]*(?:xls|csv|download)[^"]*)"', r.text, re.I)))[:30])
url = "https://www.newyorkfed.org/medialibrary/research/interactives/gscpi/downloads/gscpi_data.xlsx"
r = requests.get(url, headers=H, timeout=60)
print("NYFED", r.status_code, dict((k, r.headers.get(k)) for k in ("content-type", "last-modified", "etag")), len(r.content), r.content[:8])
import xlrd
wb = xlrd.open_workbook(file_contents=r.content)
for sh in wb.sheets():
    print(" SHEET", sh.name, sh.nrows, sh.ncols)
    rows = list(range(min(8, sh.nrows))) + list(range(max(8, sh.nrows - 4), sh.nrows))
    for i in rows:
        print("   ", i, [(sh.cell_type(i, j), sh.cell_value(i, j)) for j in range(min(sh.ncols, 5))])

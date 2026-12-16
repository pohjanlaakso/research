"""Throwaway probe (removed before the PR): StatFin CIF/FOB tables + NY Fed GSCPI file."""
import io, json, time, requests
H = {"User-Agent": "research-datalayer-probe"}
for lang in ("en", "fi"):
    for q in ("CIF", "FOB", "cif-fob", "freight", "rahti", "insurance", "vakuutus", "kuljetus"):
        url = f"https://pxdata.stat.fi/PxWeb/api/v1/{lang}/StatFin?query={q}"
        try:
            r = requests.get(url, headers=H, timeout=60)
            print("SEARCH", lang, q, r.status_code)
            if r.ok:
                for d in r.json()[:40]:
                    print("  ", d.get("path"), d.get("id"), "|", d.get("title"), "|", d.get("updated"))
        except Exception as e:
            print("SEARCH", lang, q, "ERR", e)
        time.sleep(4)
# folder listings likely to hold BoP goods adjustment / transport services
for path in ("tpulk", "uvliik", "kan"):
    r = requests.get(f"https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/{path}", headers=H, timeout=60)
    print("LIST", path, r.status_code)
    if r.ok:
        for d in r.json():
            print("  ", d.get("id"), "|", d.get("text"))
    time.sleep(4)
for t in ("tpulk/12gf.px", "tpulk/12gq.px"):
    r = requests.get(f"https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/{t}", headers=H, timeout=60)
    print("META", t, r.status_code)
    if r.ok:
        for v in r.json().get("variables", []):
            print("  VAR", v["code"], v["text"], len(v["values"]))
            if len(v["values"]) < 120:
                for c, x in zip(v["values"], v["valueTexts"]):
                    print("     ", c, x)
    time.sleep(4)
# NY Fed GSCPI
for url in ("https://www.newyorkfed.org/medialibrary/research/interactives/gscpi/downloads/gscpi_data.xlsx",
            "https://www.newyorkfed.org/research/policy/gscpi"):
    r = requests.get(url, headers=H, timeout=60)
    print("NYFED", url, r.status_code, r.headers.get("content-type"), len(r.content))
    if url.endswith(".xlsx") and r.ok:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True, data_only=True)
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(values_only=True))
            print(" SHEET", ws.title, len(rows))
            for row in rows[:8] + rows[-4:]:
                print("   ", row[:6])
    elif r.ok:
        import re
        print("  links:", sorted(set(re.findall(r'href="([^"]*(?:xls|csv)[^"]*)"', r.text)))[:20])

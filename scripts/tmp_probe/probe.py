"""Throwaway discovery probe 2 (removed before the PR)."""
import re, io, sys, zipfile, html, json
import requests
S = requests.Session(); S.headers["User-Agent"] = "research-datalayer-probe/0.1"
D = "https://www.cepii.fr/DATA_DOWNLOAD/"

def head(u):
    try:
        r = S.head(u, timeout=60, allow_redirects=True)
        print(f"HEAD {u} -> {r.status_code} len={r.headers.get('content-length')} mod={r.headers.get('last-modified')} type={r.headers.get('content-type')}")
    except Exception as e:
        print("HEAD", u, "ERR", e)

def strip(h):
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))

def pages():
    for i in (37, 42, 43, 41, 44, 5, 8, 17, 34, 35, 2, 29, 12, 30):
        u = f"https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id={i}"
        r = S.get(u, timeout=60); t = strip(r.text)
        j = t.find("Description")
        print(f"## {i} BODY:", t[j:j+3500])
        hrefs = sorted(set(h for h in re.findall(r'href="([^"]+)"', r.text) if "DATA_DOWNLOAD" in h or "dropbox" in h or "zenodo" in h or "bvd" in h.lower()))
        print(f"## {i} HREFS:", hrefs)

def sizes():
    for f in ["baci/data/BACI_HS92_V202601.zip", "baci/data/BACI_HS17_V202601.zip", "baci/data/BACI_HS22_V202601.zip",
              "gravity/data/Gravity_csv_V202211.zip", "trade_volume/data/trade_volume_v202507.zip",
              "IntenSE/IntenSE_2025_v1.zip", "usa_tariffs/usa_tariffs_20260907.zip", "geodep/geodep_M_hs22.csv",
              "geodep/geodep_X_hs22.csv", "ProTEE/ProTEE_0_1.csv", "EQCHANGE/EQCHANGE_weighting_matrices.zip",
              "tradeprod/V202201/TPc_V202201.zip", "chelem/data/2022/trade_chel_20220706.csv",
              "chelem/data/2022/bop_20220706.csv", "baci/country_code.csv"]:
        head(D + f)

def peek_zip(u, maxlines=4, count_fi=None):
    r = S.get(u, timeout=600)
    print(f"GET {u} -> {r.status_code} {len(r.content)}B")
    if r.status_code != 200: return
    z = zipfile.ZipFile(io.BytesIO(r.content))
    for m in z.infolist():
        print("  member", m.filename, m.file_size)
        if m.filename.lower().endswith((".csv", ".txt")):
            with z.open(m) as fh:
                lines = []
                n = nfi = 0
                for line in io.TextIOWrapper(fh, encoding="utf-8", errors="replace"):
                    if len(lines) < maxlines: lines.append(line.rstrip()[:300])
                    n += 1
                    if count_fi and n > 1:
                        p = line.split(",")
                        if len(p) > 2 and (p[1] == "246" or p[2] == "246"): nfi += 1
                print("    head:", lines); print("    lines:", n, "FI rows:", nfi if count_fi else "-")

def files():
    peek_zip(D + "trade_volume/data/trade_volume_v202507.zip", 6)
    peek_zip(D + "IntenSE/IntenSE_2025_v1.zip", 4)
    peek_zip(D + "usa_tariffs/usa_tariffs_20260907.zip", 4)
    for f in ["geodep/geodep_X_hs22.csv", "ProTEE/ProTEE_0_1.csv", "chelem/data/2022/trade_chel_20220706.csv"]:
        r = S.get(D + f, timeout=300, stream=True)
        print("GET", f, r.status_code); print("   ", [l[:300] for l in list(r.iter_lines(decode_unicode=True))[:4]] if r.status_code == 200 else "")
    peek_zip(D + "baci/data/BACI_HS22_V202601.zip", 3, count_fi=True)

def vero():
    B = "https://vero2.stat.fi/PXWeb/api/v1/fi/Vero/"
    q = {"query": [{"code": "Ilmoitusjakso", "selection": {"filter": "item", "values": ["Y"]}},
                   {"code": "Muuttuja", "selection": {"filter": "item", "values": ["alv_vero_tavara_eu", "alv_vero_tavara_eu_ulkop"]}},
                   {"code": "Tiedot", "selection": {"filter": "item", "values": ["Arvo"]}},
                   {"code": "Verokausi", "selection": {"filter": "top", "values": ["3"]}}],
         "response": {"format": "json-stat2"}}
    r = S.post(B + "Arvonlisavero/alv_101.px", json=q, timeout=60)
    print("POST alv_101 sel ->", r.status_code, r.text[:600])
    r = S.post(B + "Arvonlisavero/alv_101.px", json={"query": [], "response": {"format": "json-stat2"}}, timeout=60)
    print("POST alv_101 whole ->", r.status_code, len(r.content), r.text[:200])
    for t in ("Arvonlisavero/alv_103.px", "Verotulojen_kehitys/010_verottol_tau_101.px"):
        m = S.get(B + t, timeout=60).json()
        v = [x for x in m["variables"] if x["code"] == "Toimiala"][0]
        print(t, "Toimiala codes len<=2:", [(c, tx[:40]) for c, tx in zip(v["values"], v["valueTexts"]) if len(c) <= 2 or c in ("SSS", "SSSSS")])
    # documentation pages of Vero statistics
    for u in ["https://vero2.stat.fi/PXWeb/pxweb/fi/Vero/Vero__Arvonlisavero/alv_101.px/",
              "https://www.vero.fi/tietoa-verohallinnosta/tilastot/"]:
        try:
            r = S.get(u, timeout=60); print("GET", u, r.status_code, len(r.content))
        except Exception as e: print(u, e)

for w in (sys.argv[1:] or ["vero", "sizes", "pages", "files"]):
    try: globals()[w]()
    except Exception as e: print(w, "FAILED", repr(e))

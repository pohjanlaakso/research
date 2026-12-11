"""TEMPORARY probe (removed before the PR is merged): which nowcasting indicators exist
for Finland on already-approved sources (StatFin PxWeb, Eurostat). Prints status,
table titles, dimensions and latest periods only."""
import json, requests
S = requests.Session()
SF = "https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/"
def get(u, **k):
    try:
        r = S.get(u, timeout=60, **k); return r.status_code, r
    except Exception as e:
        return "ERR", e
code, r = get(SF)
print("statfin root", code)
dbs = r.json() if code == 200 else []
KEY = ("order", "turnover", "industrial output", "production", "shipping", "transport", "confiden", "port", "volume index", "manufactur", "trade")
for d in dbs:
    c, rr = get(SF + d["id"] + "/")
    if c != 200: continue
    for t in rr.json():
        txt = (d["text"] + " | " + t.get("text", "")).lower()
        if any(k in txt for k in KEY) and t.get("type") == "t":
            print("SF", d["id"] + "/" + t["id"], "|", d["text"], "|", t["text"], "|", t.get("updated"))
ES = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
for ds, q in [("ei_bsin_m_r2", {"geo": "FI", "s_adj": "SA", "lastTimePeriod": 2}),
              ("ei_bssi_m_r2", {"geo": "FI", "s_adj": "SA", "lastTimePeriod": 2}),
              ("sts_inpr_m", {"geo": "FI", "lastTimePeriod": 2, "nace_r2": "C"}),
              ("sts_intvnd_m", {"geo": "FI", "lastTimePeriod": 2}),
              ("sts_intv_m", {"geo": "FI", "lastTimePeriod": 2, "nace_r2": "C"}),
              ("mar_go_qm_fi", {"lastTimePeriod": 2}),
              ("teibs010", {"geo": "FI"})]:
    c, rr = get(ES + ds, params=q)
    if c != 200:
        print("ES", ds, c, (rr.text[:200] if hasattr(rr, "text") else rr)); continue
    j = rr.json()
    dims = {k: list(v["category"]["label"].items())[:12] for k, v in j["dimension"].items() if k not in ("geo", "freq")}
    print("ES", ds, "|", j.get("label"), "| updated", j.get("updated"), "| n", len(j.get("value", {})))
    print("   dims", json.dumps(dims)[:1500])
    print("   time", list(j["dimension"]["time"]["category"]["label"])[-2:])

"""TEMPORARY probe (removed before the PR is merged): IMF primary commodity prices, keys."""
import csv
import io
import requests

B = "https://api.imf.org/external/sdmx/2.1/"
r = requests.get(B + "data/IMF.RES,PCPS/G001..*.M?startPeriod=2026-01",
                 headers={"Accept": "application/vnd.sdmx.data+csv;version=1.0.0"}, timeout=120)
print("data G001..*.M", r.status_code, len(r.content))
rows = list(csv.DictReader(io.StringIO(r.text)))
seen = {}
for x in rows:
    k = (x["COUNTRY"], x["INDICATOR"], x["DATA_TRANSFORMATION"], x["FREQUENCY"])
    seen.setdefault(k, (x["TIME_PERIOD"], x["OBS_VALUE"], x.get("FULL_DESCRIPTION", "")[:90], x.get("SCALE"), x.get("CURRENCY")))
for k, v in sorted(seen.items()):
    if any(s in k[1] for s in ("PALL", "PNRG", "POIL", "PNGAS", "PNFUEL", "PMETA", "PRAWM", "PFOOD", "PCOAL", "PPULP", "PLOGS", "PINDU")):
        print("key", ".".join(k), "|", v)
print("n keys", len(seen))

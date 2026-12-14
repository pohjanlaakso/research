"""TEMPORARY probe (removed before the PR is merged): IMF primary commodity prices."""
import re
import time
import requests

B = "https://api.imf.org/external/sdmx/2.1/"
H = {"Accept": "application/vnd.sdmx.structure+xml;version=2.1"}
r = requests.get(B + "dataflow/all", headers=H, timeout=60)
print("dataflow/all", r.status_code, len(r.content))
for m in re.finditer(r'<str:Dataflow([^>]*)>', r.text):
    if "PCP" in m.group(1) or "COMM" in m.group(1).upper():
        print("flow", m.group(1)[:200])
time.sleep(2)
for flow in ("IMF.RES/PCPS/latest", "IMF.RES/PCPS"):
    r = requests.get(B + "dataflow/" + flow + "?references=all", headers=H, timeout=60)
    print("struct", flow, r.status_code, len(r.content))
    if r.ok:
        print(" dims", re.findall(r'<str:Dimension id="([^"]+)"', r.text))
        print(" codelists", re.findall(r'<str:Codelist[^>]*id="([^"]+)"', r.text))
        for m in re.finditer(r'<str:Code id="([^"]+)"[^>]*>\s*<com:Name[^>]*>([^<]*)', r.text):
            n = m.group(2).lower()
            if any(k in n for k in ("crude", "all commodit", "brent", "natural gas", "energy", "pulp", "metals", "index", "usd", "dollar", "monthly")):
                print("  code", m.group(1), "|", m.group(2))
        break
    time.sleep(2)
time.sleep(2)
for key in ("all", "W00.PALLFNF.IX.M", "G001.PALLFNF.IX.M", "W00.POILBRE.USD.M", "G001.POILBRE.USD.M"):
    r = requests.get(B + "data/IMF.RES,PCPS/" + key + "?startPeriod=2025-01",
                     headers={"Accept": "application/vnd.sdmx.data+csv;version=1.0.0"}, timeout=90)
    print("data", key, r.status_code, len(r.content), r.text[:400].replace("\n", " | "))
    time.sleep(2)

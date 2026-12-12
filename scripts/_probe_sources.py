"""TEMPORARY probe (removed before the PR is merged): OECD composite leading indicator
dataflow, its dimensions and a small sample for Germany."""
import requests
B = "https://sdmx.oecd.org/public/rest/"
r = requests.get(B + "dataflow/OECD.SDD.STES/DSD_STES@DF_CLI/latest?references=datastructure", timeout=90,
                 headers={"Accept": "application/vnd.sdmx.structure+json; charset=utf-8; version=1.0"})
print("structure", r.status_code)
if r.ok:
    j = r.json()
    for ds in j["data"].get("dataStructures", []):
        for d in ds["dataStructureComponents"]["dimensionList"]["dimensions"]:
            print("DIM", d["id"], d.get("localRepresentation", {}).get("enumeration", ""))
    for df in j["data"].get("dataflows", []):
        print("FLOW", df["agencyID"], df["id"], df["version"], df.get("name"))
r = requests.get(B + "data/OECD.SDD.STES,DSD_STES@DF_CLI,/DEU.M......", params={"startPeriod": "2026-01"},
                 headers={"Accept": "application/vnd.sdmx.data+csv; charset=utf-8"}, timeout=90)
print("data", r.status_code)
print(r.text[:3000])

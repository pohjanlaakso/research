"""TEMPORARY probe (removed before the PR is merged): dimensions of candidate StatFin
tables for round-two nowcasting indicators."""
import time, requests
SF = "https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/"
for t in ["teul/statfin_teul_pxt_14mi.px", "tlv/statfin_tlv_pxt_14ms.px", "ttvi/statfin_ttvi_pxt_14mh.px",
          "uvliik/statfin_uvliik_pxt_12is.px", "uvliik/statfin_uvliik_pxt_12iy.px"]:
    time.sleep(4)
    r = requests.get(SF + t, timeout=60)
    print("TABLE", t, r.status_code)
    if r.status_code != 200:
        time.sleep(4); r = requests.get(SF + t.split("/")[0] + "/" + t.split("_")[-1], timeout=60)
        print("TABLE-ALT", t.split("_")[-1], r.status_code)
        if r.status_code != 200: continue
    j = r.json()
    print("  title", j.get("title"))
    for v in j["variables"]:
        vals = list(zip(v["values"], v["valueTexts"]))
        print("  VAR", v["code"], "|", v["text"], "| n", len(vals), "|", vals[:25] if v["code"].lower() not in ("kuukausi", "month") else (vals[:2], vals[-2:]))

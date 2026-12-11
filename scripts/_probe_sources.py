"""TEMPORARY probe (removed before the PR is merged): candidate StatFin tables for
round-two nowcasting indicators. Prints table ids, titles and update times only."""
import time, requests
SF = "https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/"
for d in ["tti", "ttvi", "uvliik", "teul", "thi", "kttav", "tlv", "ttut", "pthi", "rtie"]:
    time.sleep(4)
    r = requests.get(SF + d + "/", timeout=60)
    if r.status_code != 200:
        print("SF-FAIL", d, r.status_code); continue
    for t in r.json():
        if t.get("type") == "t":
            print("SF", d + "/" + t["id"], "|", t["text"][:150], "|", t.get("updated"))
for path in ["tti/statfin_tti_pxt_13ss.px", "ttvi/statfin_ttvi_pxt_13t5.px"]:
    pass

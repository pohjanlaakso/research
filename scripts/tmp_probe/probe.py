"""Throwaway discovery probe (removed before the PR): Vero PxWeb and CEPII."""
import re, sys, json, html
import requests

S = requests.Session()
S.headers["User-Agent"] = "research-datalayer-probe/0.1"

def get(url, **kw):
    try:
        r = S.get(url, timeout=60, **kw)
        print(f"GET {url} -> {r.status_code} {r.headers.get('content-type','')} {len(r.content)}B")
        return r
    except Exception as e:
        print(f"GET {url} -> ERR {e}")
        return None

def vero():
    print("=== VERO ===")
    for lang in ("fi", "en", "sv"):
        get(f"https://vero2.stat.fi/PXWeb/api/v1/{lang}/")
    base = "https://vero2.stat.fi/PXWeb/api/v1/fi/Vero/"
    tables = []
    def walk(path, depth):
        r = get(base + path)
        if r is None or r.status_code != 200:
            return
        try:
            items = r.json()
        except Exception:
            print("  not json:", r.text[:300]); return
        for it in items:
            p = path + it["id"] + ("/" if it.get("type") == "l" else "")
            print("  " * depth, it.get("type"), p, "|", it.get("text"), "|", it.get("updated", ""))
            if it.get("type") == "l" and depth < 4:
                walk(p, depth + 1)
            elif it.get("type") == "t":
                tables.append((p, it.get("text", "")))
    walk("", 0)
    kw = re.compile(r"arvonlis|alv|vienti|vie|tuont|palaut|yhteis|EU|nolla|ulkomaa|kansainv|valmiste|tulli|kuukau|neljänn", re.I)
    for p, t in tables:
        if kw.search(t) or kw.search(p):
            r = get(base + p)
            if r is not None and r.status_code == 200:
                try:
                    m = r.json()
                except Exception:
                    continue
                print("META", p, "|", m.get("title"))
                for v in m.get("variables", []):
                    vals = list(zip(v["values"], v["valueTexts"]))
                    print("   var", v["code"], "|", v["text"], "| n=", len(vals), "| time" if v.get("time") else "")
                    for c, tx in (vals if len(vals) <= 60 else vals[:8] + [("...", "...")] + vals[-5:]):
                        print("      ", c, "|", tx)

def strip(h):
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))

def cepii():
    print("=== CEPII ===")
    idx = "https://www.cepii.fr/cepii/en/bdd_modele/bdd_modele.asp"
    r = get(idx)
    if r is None: return
    links = sorted(set(re.findall(r'href="([^"]*bdd_modele/(?:presentation|bdd_modele_item)[^"]*)"', r.text, re.I)))
    print("index text:", strip(r.text)[:2500])
    print("links:", links)
    seen = set()
    for l in links:
        u = requests.compat.urljoin(idx, html.unescape(l))
        if u in seen: continue
        seen.add(u)
        p = get(u)
        if p is None or p.status_code != 200: continue
        t = strip(p.text)
        print("---", u)
        print("  TEXT:", t[:1800])
        for m in re.finditer(r"(licen[cs]e|registration|register|log ?in|free|Etalab|subscri|restricted|access|download)", t, re.I):
            print("  KW:", t[max(0, m.start()-150): m.end()+150])
            break
        dl = sorted(set(re.findall(r'href="([^"]+)"', p.text)))
        dl = [d for d in dl if re.search(r"download|DATA_DOWNLOAD|\.zip|\.csv|\.xlsx|\.dta|api|telecharg|register|ident", d, re.I)]
        print("  DL links:", dl[:40])
    for u in ["https://www.cepii.fr/DATA_DOWNLOAD/baci/", "https://www.cepii.fr/DATA_DOWNLOAD/gravity/",
              "https://www.cepii.fr/DATA_DOWNLOAD/", "https://www.cepii.fr/robots.txt"]:
        p = get(u)
        if p is not None: print("   ", strip(p.text)[:800])

if __name__ == "__main__":
    which = sys.argv[1:] or ["vero", "cepii"]
    for w in which:
        try:
            globals()[w]()
        except Exception as e:
            print(w, "FAILED", e)

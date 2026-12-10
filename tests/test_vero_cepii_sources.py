"""Offline tests for the Tax Administration (vero) and CEPII source modules."""
import io
import json
import zipfile

from datalayer import registry, sources


def series(source, request, freq="M"):
    return registry.Series(id="T", source=source, description="d", units="u", transform="none",
                           frequency=freq, request=request, vintage="", sha256="", verified=False)


def test_vero_posts_a_pxweb_selection_to_the_vero_database():
    q = [{"code": "Muuttuja", "selection": {"filter": "item", "values": ["alv_vero_netto"]}}]
    req = sources.module("vero").build(series("vero", {"path": "Arvonlisavero/alv_101.px", "query": q}))
    assert req.method == "POST"
    assert req.url == "https://vero2.stat.fi/PXWeb/api/v1/fi/Vero/Arvonlisavero/alv_101.px"
    assert req.json == {"query": q, "response": {"format": "json-stat2"}}


def test_vero_metadata_mode_is_a_get():
    req = sources.module("vero").build(series("vero", {"path": "Arvonlisavero/alv_101.px",
                                                       "mode": "metadata"}))
    assert req.method == "GET" and req.json is None


def test_vero_parses_jsonstat2_and_reads_updated_as_vintage():
    ds = {"version": "2.0", "class": "dataset", "updated": "2026-11-19T06:00:00Z",
          "id": ["Verokausi", "Muuttuja"], "size": [2, 1], "role": {"time": ["Verokausi"]},
          "dimension": {"Verokausi": {"category": {"index": {"2026M08": 0, "2026M09": 1}}},
                        "Muuttuja": {"category": {"index": {"alv_vero_netto": 0}}}},
          "value": [1.5, 2.5]}
    raw = json.dumps(ds).encode()
    mod = sources.module("vero")
    rows = mod.parse(raw)
    assert [(r["period"], r["value"], r["Muuttuja"]) for r in rows] == [
        ("2026M08", 1.5, "alv_vero_netto"), ("2026M09", 2.5, "alv_vero_netto")]
    assert mod.source_vintage(raw) == "2026-11-19"


def zipped(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


def test_cepii_reads_every_csv_in_a_zip_with_year_as_period():
    raw = zipped({
        "agg.csv": "aggregation_level,year,trade_value_dollars,price_index,trade_value_base100,"
                   "trade_volume_base100\nyear,2000,6497796.107,100,100,100\n",
        "stage.csv": "aggregation_level,year,production_stage,trade_value_dollars,price_index,"
                     "trade_value_base100,trade_volume_base100\n"
                     "Year x Production stage,2001,Primary goods,1,90.5,93.1,102.8\n",
        "readme.txt": "not data"})
    mod = sources.module("cepii")
    assert mod.ext(raw) == "zip"
    rows = mod.parse(raw)
    assert [(r["member"], r["period"], r["value"]) for r in rows] == [
        ("agg.csv", "2000", 100.0), ("stage.csv", "2001", 102.8)]
    assert rows[1]["production_stage"] == "Primary goods" and rows[1]["price_index"] == "90.5"
    assert mod.source_vintage(raw) is None


def test_cepii_plain_csv_and_baci_style_columns():
    rows = sources.module("cepii").parse(b"t,i,j,k,v,q\n2024,246,752,440710,12.5,3.0\n")
    assert rows[0]["period"] == "2024" and rows[0]["value"] == 12.5 and rows[0]["i"] == "246"


def test_cepii_request_is_the_file_url():
    url = "https://www.cepii.fr/DATA_DOWNLOAD/trade_volume/data/trade_volume_v202507.zip"
    req = sources.module("cepii").build(series("cepii", {"url": url}, "A"))
    assert req.method == "GET" and req.url == url

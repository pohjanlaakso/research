"""Offline tests for the ECB Data Portal source module."""
import pytest

from datalayer import registry, sources

CSV = (b"KEY,FREQ,FCT_HORIZON,TIME_PERIOD,OBS_VALUE\n"
       b"SPF.Q.X,Q,P9M,2027-Q2,1.25\nSPF.Q.X,Q,LT,2026-Q4,\nSPF.Q.X,Q,LT,2026-Q3,1.5\n")


def test_build_joins_flow_and_key():
    s = registry.Series(id="T", source="ecb", description="d", units="u", transform="none", frequency="Q",
                        request={"flow": "SPF", "key": "Q.U2.RGDP.POINT.P9M+LT.Q.AVG"},
                        vintage="", sha256="", verified=False)
    req = sources.module("ecb").build(s)
    assert req.url == "https://data-api.ecb.europa.eu/service/data/SPF/Q.U2.RGDP.POINT.P9M+LT.Q.AVG"
    assert req.params == {"format": "csvdata"}


def test_parse_keeps_dimensions_and_skips_empty_values():
    rows = sources.module("ecb").parse(CSV)
    assert [(r["period"], r["value"], r["FCT_HORIZON"]) for r in rows] == [
        ("2027-Q2", 1.25, "P9M"), ("2026-Q3", 1.5, "LT")]


def test_parse_fails_on_an_empty_payload():
    with pytest.raises(ValueError, match="no observations"):
        sources.module("ecb").parse(b"KEY,TIME_PERIOD,OBS_VALUE\n")

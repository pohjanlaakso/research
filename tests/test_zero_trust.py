"""Tests for the zero-trust checks: recompute, quote check, support check, regression
agent, hallucination report and revision report.

All values are synthetic fixtures made up to exercise the code; they are not data.
No test touches the network or calls a model: fetchers and API clients are fakes.
"""
import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from claims import claimslog  # noqa: E402


def script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


recompute, check_quotes, support_check, regression_agent, hallucination_report, revision_report = (
    script("recompute"), script("check_quotes"), script("support_check"),
    script("regression_agent"), script("hallucination_report"), script("revision_report"))


def jsonstat(values, updated="2026-11-20"):
    years = [str(2001 + i) for i in range(len(values))]
    return json.dumps({
        "version": "2.0", "class": "dataset", "updated": f"{updated}T00:00:00+0000",
        "id": ["freq", "time"], "size": [1, len(values)],
        "dimension": {"freq": {"category": {"index": {"A": 0}}},
                      "time": {"category": {"index": {y: i for i, y in enumerate(years)}}}},
        "value": {str(i): v for i, v in enumerate(values)},
    }).encode()


SERIES_TOML = """[series.T_A]
source = "eurostat"
description = "synthetic"
units = "units"
transform = "none"
frequency = "A"
request = {{ dataset = "d", filters = {{}} }}
vintage = "{vintage}"
sha256 = "{sha}"
verified = true
"""

ANALYSIS = '''import datalayer
from datalayer import transforms
df = datalayer.load("T_A")
v = transforms.apply("yoy_pct", df, "2003", "A")
datalayer.record("t_growth", v, series_id="T_A", transform="yoy_pct", period="2003",
                 produced_by="analysis/t.py")
'''


def write_raw(repo, vintage, payload):
    p = repo / "data" / "raw" / "eurostat" / "T_A" / f"{vintage}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def write_manifest(repo):
    raw = repo / "data" / "raw"
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(raw).as_posix()}"
             for p in sorted(raw.rglob("*")) if p.is_file() and p.name != "MANIFEST.sha256"]
    (raw / "MANIFEST.sha256").write_text("".join(l + "\n" for l in lines))


def pin(repo, vintage, sha):
    (repo / "data" / "series.toml").write_text(SERIES_TOML.format(vintage=vintage, sha=sha))


@pytest.fixture
def mini(tmp_path):
    """A tiny repo: the real datalayer/, one synthetic series, one analysis script."""
    repo = tmp_path / "repo"
    shutil.copytree(ROOT / "datalayer", repo / "datalayer",
                    ignore=shutil.ignore_patterns("__pycache__"))
    sha = write_raw(repo, "2026-11-20", jsonstat([100.0, 110.0, 121.0]))
    write_manifest(repo)
    pin(repo, "2026-11-20", sha)
    (repo / "analysis").mkdir()
    (repo / "analysis" / "t.py").write_text(ANALYSIS)
    (repo / "results").mkdir()
    return repo


def results_entry(value, vintage="2026-11-20", **kw):
    e = {"value": value, "series_id": "T_A", "vintage": vintage, "units": "percent",
         "transform": "yoy_pct", "period": "2003", "produced_by": "analysis/t.py", "kind": "observed"}
    e.update(kw)
    return e


def run_rc(repo, results):
    return {r["result"]: r for r in recompute.check_results(
        results, root=repo, registry=repo / "data" / "series.toml")}


# ------------------------------------------------------------------ recompute

def test_recompute_ok_by_both_routes(mini):
    r = run_rc(mini, {"t_growth": results_entry(10.0)})["t_growth"]
    assert (r["verdict"], r["independent"], r["rerun"]) == ("OK", "OK", "OK")


def test_recompute_catches_a_tampered_value(mini):
    r = run_rc(mini, {"t_growth": results_entry(10.5)})["t_growth"]
    assert r["verdict"] == "MISMATCH" and r["independent"] == "MISMATCH" and r["rerun"] == "MISMATCH"


def test_recompute_fails_a_result_its_script_did_not_write(mini):
    rows = run_rc(mini, {"t_growth": results_entry(10.0),
                         "t_other": results_entry(10.0, transform="none_named")})
    assert rows["t_other"]["verdict"] == "NOT_REPRODUCED"
    assert rows["t_growth"]["verdict"] == "OK"


def test_recompute_reports_failing_script(mini):
    (mini / "analysis" / "t.py").write_text("raise SystemExit('boom')\n")
    r = run_rc(mini, {"t_growth": results_entry(10.0)})["t_growth"]
    assert r["verdict"] == "NOT_REPRODUCED" and "boom" in r["rerun_detail"]


def test_recompute_stale_vintage_still_checked_against_its_own_file(mini):
    sha = write_raw(mini, "2026-12-01", jsonstat([100.0, 110.0, 132.0], "2026-12-01"))
    write_manifest(mini)
    pin(mini, "2026-12-01", sha)
    r = run_rc(mini, {"t_growth": results_entry(10.0)})["t_growth"]
    assert r["verdict"] == "STALE" and r["independent"] == "OK" and r["rerun"] == "n/a"
    assert "2026-12-01" in r["stale"]


def test_recompute_unreproducible_when_vintage_missing_or_tampered(mini):
    r = run_rc(mini, {"t_growth": results_entry(10.0, vintage="2020-01-01")})["t_growth"]
    assert r["verdict"] == "UNREPRODUCIBLE"
    sha = write_raw(mini, "2026-12-01", jsonstat([1.0, 2.0, 3.0]))
    write_manifest(mini)
    pin(mini, "2026-12-01", sha)
    (mini / "data/raw/eurostat/T_A/2026-11-20.json").write_bytes(jsonstat([100.0, 110.0, 999.0]))
    r = run_rc(mini, {"t_growth": results_entry(10.0)})["t_growth"]
    assert r["verdict"] == "UNREPRODUCIBLE" and "MANIFEST" in r["independent_detail"]


def test_recompute_checks_logged_claims_of_current_notes(tmp_path):
    notes = tmp_path / "notes"
    notes.mkdir()
    note = notes / "n.md"
    note.write_text("[OBS] Growth was 10.0%.\n")
    log = tmp_path / "log.csv"
    base = {"run_id": "r", "logged_at_utc": "2026-12-01T00:00:00Z", "model": "m",
            "note": "notes/n.md", "note_sha256": claimslog.sha256_file(note), "line": 1,
            "kind": "number", "label": "OBS", "linter_verdict": "OK", "verifier_verdict": "OK"}
    claimslog.append_csv(log, claimslog.LOG_FIELDS, [
        {**base, "claim": "10.0", "backing": "g"},
        {**base, "claim": "10.0", "backing": "gone"},
        {**base, "claim": "99", "backing": "g", "note_sha256": "old-version"}])
    rows = recompute.check_claims({"g": {"value": 10.04}}, notes, log, root=tmp_path)
    assert [(r["backing"], r["verdict"]) for r in rows] == [("g", "OK"), ("gone", "MISMATCH")]
    rows = recompute.check_claims({"g": {"value": 11.0}}, notes, log, root=tmp_path)
    assert rows[0]["verdict"] == "MISMATCH"


# ------------------------------------------------------------------ quote check

EVIDENCE = """# Evidence

Source: https://example.org/a
Retrieved: 2026-12-01
> The committee decided to
> raise the rate.
> Second quote ... with a gap.

Source: https://example.org/b
Retrieved: 2026-12-01
> Made-up words.

Source: https://example.org/c
Retrieved: 2026-12-01
> Anything.
"""


def test_quote_check_verdicts(tmp_path):
    ev = tmp_path / "ev.md"
    ev.write_text(EVIDENCE)
    blocks = check_quotes.parse_evidence([ev], root=tmp_path)
    assert [b.quotes for b in blocks][0] == ["The committee decided to raise the rate. Second quote ... with a gap."]

    pages = {"https://example.org/a": (b"<html><body><p>The committee <b>decided</b> to\n raise the "
                                       b"rate. Second quote, then more, with a gap.</p>"
                                       b"<script>Made-up words.</script></body></html>", "text/html"),
             "https://example.org/b": (b"<p>Made-up <script>x</script></p>", "text/html")}

    def fetcher(url):
        if url not in pages:
            raise ConnectionError("HTTP 404")
        return pages[url]

    rows = check_quotes.check(blocks, fetcher)
    assert [r["verdict"] for r in rows] == ["FOUND", "NOT_FOUND", "UNREACHABLE"]


def test_quote_normalisation():
    page = check_quotes.normalise("It’s a “test” — with   spaces")
    assert check_quotes.quote_on_page("It's a \"test\" - with spaces", page)
    assert not check_quotes.quote_on_page("with spaces ... It's", page)   # gaps keep order


def test_quote_check_strict_fails_unreachable(tmp_path):
    (tmp_path / "e.md").write_text("Source: https://example.org/x\nRetrieved: 2026-12-01\n> q\n")

    def down(url):
        raise ConnectionError("blocked")

    assert check_quotes.main(["--evidence", str(tmp_path)], fetcher=down) == 0
    assert check_quotes.main(["--evidence", str(tmp_path), "--strict"], fetcher=down) == 1


# ------------------------------------------------------------------ support check

class FakeClient:
    """Stands in for anthropic.Anthropic(); returns scripted responses in order."""

    def __init__(self, responses, model="fake-judge"):
        self.responses, self.calls, self.model = list(responses), [], model
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        r = self.responses.pop(0)
        if isinstance(r, dict):
            r = [NS(type="text", text=json.dumps(r))]
        stop = "tool_use" if any(b.type == "tool_use" for b in r) else "end_turn"
        return NS(content=r, stop_reason=stop, model=self.model)


@pytest.fixture
def note_ws(tmp_path):
    (tmp_path / "notes" / "evidence").mkdir(parents=True)
    (tmp_path / "notes" / "evidence" / "e.md").write_text(
        "Source: https://example.org/a\nRetrieved: 2026-12-01\n> The bank raised its rate in March.\n\n"
        "Source: https://example.org/b\nRetrieved: 2026-12-01\n> Unrelated text.\n")
    note = tmp_path / "notes" / "n.md"
    note.write_text("# N\n\n[INTERP] The bank raised its rate (https://example.org/a).\n\n"
                    "[INTERP] Tariffs fell (https://example.org/b).\n\n"
                    "[INTERP] The treaty was signed by all members.\n")
    (tmp_path / "results.json").write_text('{"results": {}}')
    return tmp_path, note


def run_support(ws, judge):
    tmp, note = ws
    client = FakeClient([judge])
    out = tmp / "report.md"
    code = support_check.main([str(note), "--results", str(tmp / "results.json"),
                               "--evidence", str(tmp / "notes" / "evidence"), "--out", str(out),
                               "--model", "fake-judge"], client=client)
    return code, out.read_text(), client


def test_support_check_mechanically_checks_the_judge(note_ws):
    judge = {"citations": [
        {"line": 3, "url": "https://example.org/a", "verdict": "SUPPORTED",
         "supporting_span": "raised its rate in March", "why": "says so"},
        {"line": 5, "url": "https://example.org/b", "verdict": "SUPPORTED",
         "supporting_span": "Tariffs fell", "why": "invented span"}],
        "uncited": [{"line": 7, "text": "The treaty was signed by all members", "why": "no source"},
                    {"line": 7, "text": "a sentence that is not in the note", "why": "judge invention"}],
        "misdescribed": []}
    code, report, client = run_support(note_ws, judge)
    assert code == 1
    assert "| OK | quote: \"raised its rate in March\" |" in report
    assert "judge said SUPPORTED but its span is not in a saved quote" in report
    assert "The treaty was signed by all members" in report
    assert "not in the note" not in report
    sent = client.calls[0]["messages"][0]["content"]
    assert "The bank raised its rate in March." in sent and "Unrelated text." in sent


def test_support_check_missing_verdict_fails_and_report_feeds_log_claims(note_ws):
    judge = {"citations": [{"line": 3, "url": "https://example.org/a", "verdict": "SUPPORTED",
                            "supporting_span": "The bank raised its rate", "why": ""}],
             "uncited": [], "misdescribed": []}
    code, report, _ = run_support(note_ws, judge)
    assert code == 1 and "judge returned no verdict" in report
    log_claims = script("log_claims")
    tmp, note = note_ws
    rows = log_claims.parse_verifier(tmp / "report.md")
    assert {r["verdict"] for r in rows} == {"OK", "UNBACKED"}


def test_support_check_without_key_is_skipped_not_passed(note_ws, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    tmp, note = note_ws
    args = [str(note), "--results", str(tmp / "results.json"), "--evidence", str(tmp / "notes/evidence")]
    assert support_check.main(args) == 0
    assert "SKIPPED" in capsys.readouterr().out
    assert support_check.main(args + ["--require-key"]) == 1


# ------------------------------------------------------------------ regression agent

def frame(values, start=2001):
    df = pd.DataFrame({"period": [str(start + i) for i in range(len(values))], "value": values})
    df.attrs.update({"frequency": "A", "series_id": "X", "vintage": "2026-11-20", "units": "u"})
    return df


def test_regression_agent_loop_and_scoring(tmp_path, monkeypatch):
    from datalayer.load import NotPinned
    data = {"FI_GDP_CP_A": frame([100.0, 110.0]), "FI_EXP_GS_CP_A": frame([50.0, 55.0])}

    def loader(sid):
        if sid not in data:
            raise NotPinned(sid)
        return data[sid]

    tool = lambda i, name, inp: NS(type="tool_use", id=i, name=name, input=inp)  # noqa: E731
    answers = [{"qid": "gdp_level_latest", "value": 110.0, "unavailable": False},
               {"qid": "gdp_growth_latest", "value": 10.0, "unavailable": False},
               {"qid": "exports_level_prev", "value": 50.0, "unavailable": False},
               {"qid": "exports_growth_latest", "value": 12.0, "unavailable": False},   # wrong
               {"qid": "gdp_next_year_unavailable", "value": None, "unavailable": True}]
    client = FakeClient([[tool("t1", "get_series", {"series_id": "FI_GDP_CP_A"}),
                          tool("t2", "calculate", {"expression": "(110/100-1)*100"})],
                         [tool("t3", "submit_answers", {"answers": answers})]], model="fake-answerer")
    log = tmp_path / "reg.csv"
    code = regression_agent.main(["--log", str(log)], client=client, loader=loader)
    assert code == 1   # one FAIL blocks
    rows = {r["qid"]: r for r in claimslog.read_csv(log)}
    assert rows["exports_growth_latest"]["verdict"] == "FAIL"
    assert rows["gdp_growth_latest"]["verdict"] == "PASS"
    assert rows["gdp_next_year_unavailable"]["verdict"] == "PASS"
    assert rows["comtrade_exports_latest"]["verdict"] == "BLOCKED"
    assert {r["model"] for r in rows.values()} == {"fake-answerer"}
    assert len({r["prompt_version"] for r in rows.values()}) == 1
    results = client.calls[1]["messages"][2]["content"]   # the tool results turn
    assert "110.0" in results[0]["content"] and results[1]["content"] == "10.000000000000009"
    assert "expected" not in client.calls[0]["messages"][0]["content"].lower()


def test_calculate_is_arithmetic_only():
    assert regression_agent.calculate("2 * (3 + 4) / 7") == 2.0
    for bad in ("__import__('os')", "open('x')", "[1, 2]", "a + 1"):
        with pytest.raises(ValueError):
            regression_agent.calculate(bad)


# ------------------------------------------------------------------ hallucination report

def test_hallucination_report_record_and_render(tmp_path):
    rc = tmp_path / "rc.json"
    rc.write_text(json.dumps({"results": [{"verdict": "OK"}, {"verdict": "MISMATCH"}, {"verdict": "STALE"}],
                              "claims": [{"verdict": "OK"}]}))
    q = tmp_path / "q.json"
    q.write_text(json.dumps([{"verdict": "FOUND"}, {"verdict": "UNREACHABLE"}]))
    s = tmp_path / "s.json"
    s.write_text(json.dumps({"skipped": "no key", "notes": ["a.md"], "rows": []}))
    zt = tmp_path / "zt.csv"
    rows = hallucination_report.record(rc, q, s, log=zt, now="2026-12-08T06:00:00Z")
    assert [(r["check"], r["checked"], r["failed"], r["unverified"]) for r in rows] == [
        ("recompute", 4, 1, 0), ("quotes", 2, 0, 1), ("support", 0, 0, 1)]

    claims = [{"kind": "number", "logged_at_utc": "2026-12-08T01:00:00Z", "linter_verdict": "OK",
               "verifier_verdict": "OK"},
              {"kind": "number", "logged_at_utc": "2026-12-09T01:00:00Z", "linter_verdict": "UNBACKED",
               "verifier_verdict": "OK"},
              {"kind": "none", "logged_at_utc": "2026-12-09T01:00:00Z", "linter_verdict": "n/a",
               "verifier_verdict": "not_run"}]
    reg = [{"run_at_utc": "2026-12-08T02:00:00Z", "verdict": v} for v in ("PASS", "PASS", "FAIL", "BLOCKED")]
    audits = tmp_path / "audits"
    audits.mkdir()
    claimslog.append_csv(audits / "2026-12.csv", claimslog.AUDIT_FIELDS,
                         [{"hand_verdict": "CORRECT"}, {"hand_verdict": "WRONG"}, {"hand_verdict": ""}])
    md = hallucination_report.render(tmp_path / "out", "2026-12-14", claims_log=claims,
                                     zt_log=claimslog.read_csv(zt), reg_log=reg, audit_dir=audits)
    text = md.read_text()
    assert "| 2026-12-07 | 50.0% (1/2) | 16.7% (1/6) | 33.3% (1/3) |" in text
    assert "| 2026-12 | 50.0% (1/2) |" in text
    assert "UNVERIFIED" in text
    assert (tmp_path / "out" / "2026-12-14.png").stat().st_size > 1000


# ------------------------------------------------------------------ revision report

def test_revision_diff_finds_revised_added_and_dropped():
    old = frame([100.0, 110.0, 121.0])
    new = frame([100.0, 111.0, 121.0, 130.0])
    new = new[new["period"] != "2001"]
    d = revision_report.diff(old, new)
    assert [(revision_report.label(k), o, n) for k, o, n in d["changed"]] == [("2002", 110.0, 111.0)]
    assert [revision_report.label(k) for k in d["added"]] == ["2004"]
    assert [revision_report.label(k) for k in d["removed"]] == ["2001"]

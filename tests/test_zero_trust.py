"""Tests for the zero-trust checks: recompute, quote check, support check, known-answer
check, hallucination report and revision report.

All values are synthetic fixtures made up to exercise the code; they are not data.
No test touches the network or calls a model: fetchers are fakes and judge or answerer
replies are written by hand.
"""
import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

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


recompute, check_quotes, support_check, known_answers, hallucination_report, revision_report = (
    script("recompute"), script("check_quotes"), script("support_check"),
    script("known_answers"), script("hallucination_report"), script("revision_report"))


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


def model_entry(value, **kw):
    return results_entry(value, kind="model", transform="fitted", **kw)


def test_recompute_model_rtol_accepts_cpu_noise_within_it(mini):
    r = run_rc(mini, {"t_growth": model_entry(10.0005, rtol=1e-4)})["t_growth"]
    assert r["verdict"] == "OK" and "rtol" in r["rerun_detail"]


def test_recompute_without_rtol_stays_exact(mini):
    r = run_rc(mini, {"t_growth": model_entry(10.0005)})["t_growth"]
    assert r["verdict"] == "MISMATCH"


def test_recompute_rtol_is_capped_and_ignored_for_observed(mini):
    capped = run_rc(mini, {"t_growth": model_entry(10.5, rtol=0.5)})["t_growth"]
    assert capped["verdict"] == "MISMATCH"
    observed = run_rc(mini, {"t_growth": results_entry(10.0005, rtol=1e-3)})["t_growth"]
    assert observed["verdict"] == "MISMATCH"


def test_record_rtol_only_for_model_and_capped(tmp_path):
    from datalayer import results as dr
    kw = dict(series_id="FI_QNA_EXP_Q", transform="t", period="2026Q3",
              produced_by="scripts/recompute.py", path=tmp_path / "r.json")
    with pytest.raises(ValueError):
        dr.record("a", 1.0, rtol=1e-4, **kw)                      # observed
    with pytest.raises(ValueError):
        dr.record("a", 1.0, kind="model", rtol=1e-2, **kw)        # above MAX_RTOL
    assert dr.record("a", 1.0, kind="model", rtol=1e-4, **kw)["rtol"] == 1e-4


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


def sc(ws, *args):
    tmp, _ = ws
    return support_check.main(["--results", str(tmp / "results.json"), "--evidence",
                               str(tmp / "notes" / "evidence"), "--store", str(tmp / "support.json"), *args])


def judge_file(ws, judge):
    f = ws[0] / "judge.json"
    f.write_text(json.dumps(judge))
    return f


GOOD = {"citations": [
    {"line": 3, "url": "https://example.org/a", "verdict": "SUPPORTED",
     "supporting_span": "raised its rate in March", "why": "says so"},
    {"line": 5, "url": "https://example.org/b", "verdict": "SUPPORTED",
     "supporting_span": "Unrelated text", "why": "fine"}], "uncited": [], "misdescribed": []}


def test_support_prepare_shows_the_judge_only_the_note_quotes_and_results(note_ws, capsys):
    tmp, note = note_ws
    out = tmp / "p.md"
    assert sc(note_ws, "prepare", str(note), "--out", str(out)) == 0
    text = out.read_text()
    assert "The bank raised its rate in March." in text and "Unrelated text." in text
    assert "   3| [INTERP] The bank raised its rate" in text and '"citations"' in text


def test_support_record_checks_the_judge_mechanically(note_ws, capsys):
    tmp, note = note_ws
    judge = {"citations": [
        {"line": 3, "url": "https://example.org/a", "verdict": "SUPPORTED",
         "supporting_span": "raised its rate in March", "why": "says so"},
        {"line": 5, "url": "https://example.org/b", "verdict": "SUPPORTED",
         "supporting_span": "Tariffs fell", "why": "invented span"}],
        "uncited": [{"line": 7, "text": "The treaty was signed by all members", "why": "no source"},
                    {"line": 7, "text": "a sentence that is not in the note", "why": "judge invention"}],
        "misdescribed": []}
    report = tmp / "verifier.md"
    assert sc(note_ws, "record", str(note), "--judge", str(judge_file(note_ws, judge)),
              "--judge-model", "m", "--out", str(report)) == 1
    text = report.read_text()
    assert '| OK | quote: "raised its rate in March" |' in text
    assert "judge said SUPPORTED but its span is not in a saved quote" in text
    assert "The treaty was signed by all members" in text and "not in the note" not in text
    rows = script("log_claims").parse_verifier(report)        # feeds log_claims --verifier-report
    assert {r["verdict"] for r in rows} == {"OK", "UNBACKED"}


def test_support_verify_missing_ok_stale_and_tampered(note_ws, capsys):
    tmp, note = note_ws
    assert sc(note_ws, "verify", str(tmp / "notes")) == 1
    assert "MISSING" in capsys.readouterr().out
    assert sc(note_ws, "record", str(note), "--judge", str(judge_file(note_ws, GOOD)), "--judge-model", "m") == 0
    assert sc(note_ws, "verify", str(tmp / "notes")) == 0
    # a stored "OK" is not trusted: verify re-derives it from the stored reply
    store = json.loads((tmp / "support.json").read_text())
    entry = store["notes"][support_check.rel(note)]
    entry["judge"]["citations"][1]["supporting_span"] = "made up"
    (tmp / "support.json").write_text(json.dumps(store))
    capsys.readouterr()
    assert sc(note_ws, "verify", str(tmp / "notes")) == 1
    assert "FAILING" in capsys.readouterr().out
    # editing the quotes the note relies on makes the check stale
    sc(note_ws, "record", str(note), "--judge", str(judge_file(note_ws, GOOD)), "--judge-model", "m")
    ev = tmp / "notes" / "evidence" / "e.md"
    ev.write_text(ev.read_text().replace("in March", "in May"))
    capsys.readouterr()
    assert sc(note_ws, "verify", str(tmp / "notes")) == 1
    assert "STALE" in capsys.readouterr().out


def test_support_record_rejects_malformed_reply(note_ws):
    _, note = note_ws
    bad = judge_file(note_ws, {"citations": [{"line": "3"}], "uncited": [], "misdescribed": []})
    assert sc(note_ws, "record", str(note), "--judge", str(bad), "--judge-model", "m") == 2


# ------------------------------------------------------------------ known-answer check

def frame(values, start=2001):
    df = pd.DataFrame({"period": [str(start + i) for i in range(len(values))], "value": values})
    df.attrs.update({"frequency": "A", "series_id": "X", "vintage": "2026-11-20", "units": "u"})
    return df


@pytest.fixture
def ka_loader():
    from datalayer.load import NotPinned
    data = {"FI_GDP_CP_A": frame([100.0, 110.0]), "FI_EXP_GS_CP_A": frame([50.0, 55.0])}

    def loader(sid):
        if sid not in data:
            raise NotPinned(sid)
        return data[sid]
    return loader


def test_known_answers_prompt_has_questions_not_answers(ka_loader, tmp_path):
    out = tmp_path / "q.md"
    assert known_answers.main(["prompt", "--out", str(out)], loader=ka_loader) == 0
    text = out.read_text()
    assert "gdp_growth_latest" in text and "in 2002" in text and "UNAVAILABLE" in text
    assert "110.0" not in text and "10.0" not in text


def test_known_answers_record_and_verify(ka_loader, tmp_path, capsys):
    store, log = tmp_path / "ka.json", tmp_path / "reg.csv"
    answers = {"gdp_level_latest": 110.0, "gdp_growth_latest": 10.0, "exports_level_prev": 50.0,
               "exports_growth_latest": 10.0, "gdp_next_year_unavailable": "UNAVAILABLE"}
    f = tmp_path / "a.json"
    assert known_answers.main(["--store", str(store), "verify"], loader=ka_loader) == 1   # MISSING
    f.write_text(json.dumps(answers))
    assert known_answers.main(["--store", str(store), "record", str(f), "--model", "m"],
                              loader=ka_loader, log=log) == 0
    rows = {r["qid"]: r for r in claimslog.read_csv(log)}
    assert rows["comtrade_exports_latest"]["verdict"] == "BLOCKED"
    assert {r["prompt_version"] for r in rows.values()} == {known_answers.fingerprint()[:12]}
    capsys.readouterr()
    assert known_answers.main(["--store", str(store), "verify"], loader=ka_loader) == 0
    assert "OK: 5 pass, 0 fail, 1 blocked" in capsys.readouterr().out
    # verify re-scores the stored answers itself
    rec = json.loads(store.read_text())
    rec["answers"]["exports_growth_latest"] = 12.0
    store.write_text(json.dumps(rec))
    assert known_answers.main(["--store", str(store), "verify"], loader=ka_loader) == 1
    rec["fingerprint"] = "0" * 64
    store.write_text(json.dumps(rec))
    capsys.readouterr()
    assert known_answers.main(["--store", str(store), "verify"], loader=ka_loader) == 1
    assert "STALE" in capsys.readouterr().out


def test_known_answers_fingerprint_covers_prompt_and_data(tmp_path):
    for f in known_answers.FINGERPRINT_FILES:
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("x")
    (tmp_path / "datalayer").mkdir(exist_ok=True)
    (tmp_path / "datalayer" / "load.py").write_text("x")
    base = known_answers.fingerprint(tmp_path)
    for f in ("CLAUDE.md", "data/raw/MANIFEST.sha256", "datalayer/load.py"):
        (tmp_path / f).write_text("changed")
        assert known_answers.fingerprint(tmp_path) != base
        (tmp_path / f).write_text("x")
    assert known_answers.fingerprint(tmp_path) == base


def test_known_answers_rejects_non_numeric_answers(tmp_path):
    f = tmp_path / "a.json"
    f.write_text(json.dumps({"q": "about 3"}))
    assert known_answers.main(["--store", str(tmp_path / "s.json"), "record", str(f), "--model", "m"]) == 2


# ------------------------------------------------------------------ hallucination report

def test_hallucination_report_record_and_render(tmp_path):
    rc = tmp_path / "rc.json"
    rc.write_text(json.dumps({"results": [{"verdict": "OK"}, {"verdict": "MISMATCH"}, {"verdict": "STALE"}],
                              "claims": [{"verdict": "OK"}]}))
    q = tmp_path / "q.json"
    q.write_text(json.dumps([{"verdict": "FOUND"}, {"verdict": "UNREACHABLE"}]))
    s = tmp_path / "s.json"
    s.write_text(json.dumps([{"note": "a.md", "status": "STALE", "rows": []},
                             {"note": "b.md", "status": "FAILING",
                              "rows": [{"verdict": "OK"}, {"verdict": "UNBACKED"}]}]))
    k = tmp_path / "k.json"
    k.write_text(json.dumps({"status": "OK", "detail": "", "rows": [
        {"verdict": "PASS"}, {"verdict": "FAIL"}, {"verdict": "BLOCKED"}]}))
    zt = tmp_path / "zt.csv"
    rows = hallucination_report.record(rc, q, s, k, log=zt, now="2026-12-08T06:00:00Z")
    assert [(r["check"], r["checked"], r["failed"], r["unverified"]) for r in rows] == [
        ("recompute", 4, 1, 0), ("quotes", 2, 0, 1), ("support", 2, 1, 1), ("known_answers", 2, 1, 0)]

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
    assert "| 2026-12-07 | 50.0% (1/2) | 25.0% (2/8) | 33.3% (1/3) |" in text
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

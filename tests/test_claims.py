"""Tests for the claims log, audit sampling, report and known-answer regression.

All values are synthetic fixtures made up to exercise the code; they are not data.
"""
import csv
import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from claims import claimslog  # noqa: E402
from datalayer.load import NotPinned  # noqa: E402


def script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


log_claims, audit_sample, claims_report, regression = (
    script("log_claims"), script("audit_sample"), script("claims_report"), script("regression"))


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "notes" / "evidence").mkdir(parents=True)
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "results.json").write_text(json.dumps({"results": {"g": {
        "value": 3.2147, "series_id": "S", "vintage": "2026-11-30", "units": "percent",
        "transform": "yoy_pct", "period": "2025", "produced_by": "scripts/log_claims.py"}}}))
    (tmp_path / "notes" / "n.md").write_text("[OBS] Exports grew 3.2% in 2025.\n\n[OBS] Imports grew 9.9%.\n")
    return tmp_path


def run_log(ws, *extra, run_id="r1"):
    log = ws / "log.csv"
    assert log_claims.main([str(ws / "notes"), "--model", "m", "--run-id", run_id,
                            "--results", str(ws / "results/results.json"),
                            "--evidence", str(ws / "notes/evidence"), "--log", str(log), *extra]) == 0
    return claimslog.read_csv(log)


def test_log_records_passing_and_failing_claims(ws):
    rows = run_log(ws)
    got = {(r["claim"], r["kind"], r["linter_verdict"], r["backing"]) for r in rows}
    assert got == {("3.2", "number", "OK", "g"), ("2025", "date", "OK", "g"),
                   ("9.9", "number", "UNBACKED", "")}
    assert {r["verifier_verdict"] for r in rows} == {"not_run"}
    assert {r["label"] for r in rows} == {"OBS"}
    assert rows[0]["note_sha256"] == claimslog.sha256_file(ws / "notes/n.md")


def test_verifier_report_is_merged(ws):
    rep = ws / "ver.md"
    rep.write_text(
        "| file:line | claim as written | backing | verdict | why |\n|---|---|---|---|---|\n"
        "| notes/n.md:1 | grew 3.2% | g | OK | matches |\n"
        "| notes/n.md:1 | 2025 | g | OK | period |\n"
        "| notes/n.md:3 | 9.9% | none | UNBACKED | no artifact |\n"
        "| notes/n.md:1 | Exports grew | none | MISLABELLED | interpretation as data |\n"
        "\nTotal: 4 checked\n")
    rows = run_log(ws, "--verifier-report", str(rep))
    by = {(r["claim"], r["kind"]): r for r in rows}
    assert by[("3.2", "number")]["verifier_verdict"] == "OK"
    assert by[("9.9", "number")]["verifier_verdict"] == "UNBACKED"
    extra = by[("Exports grew", "verifier")]
    assert extra["linter_verdict"] == "n/a" and extra["verifier_verdict"] == "MISLABELLED"


def test_failures_only_report_logs_reviewed_lines_as_ok(ws):
    (ws / "notes" / "n.md").write_text(
        "[OBS] Exports grew 3.2% in 2025.\n\n[OBS] Imports grew 9.9%.\n\n[OBS] Also 9.9.\n")
    rep = ws / "ver.md"
    rep.write_text(
        "| file:line | claim as written | backing | verdict | why |\n|---|---|---|---|---|\n"
        "| notes/n.md:3 | 9.9% | none | UNBACKED | no artifact |\n"
        "Reviewed: notes/n.md:1-3\n1 failure (UNBACKED)\n")
    rows = run_log(ws, "--verifier-report", str(rep))
    by = {(r["line"], r["claim"]): r["verifier_verdict"] for r in rows}
    assert by[("1", "3.2")] == "OK" and by[("1", "2025")] == "OK"   # reviewed, not listed
    assert by[("3", "9.9")] == "UNBACKED"                           # listed failure wins
    assert by[("5", "9.9")] == "not_reviewed"                       # outside the reviewed lines


def test_note_without_claims_is_still_logged(ws):
    (ws / "notes" / "n.md").write_text("No figures here.\n")
    rows = run_log(ws)
    assert [r["kind"] for r in rows] == ["none"]


def test_report_counts_fixed(ws):
    run_log(ws, run_id="r1")
    (ws / "notes" / "n.md").write_text("[OBS] Exports grew 3.2% in 2025.\n")
    rows = run_log(ws, run_id="r2")
    m = next(iter(claims_report.monthly(rows).values()))
    assert (m["checked"], m["failed"], m["fixed"], m["still_failing"]) == (5, 1, 1, 0)


def test_audit_sample_only_passing_and_reproducible(ws, tmp_path):
    rows = run_log(ws)
    month = rows[0]["logged_at_utc"][:7]
    pool = audit_sample.eligible(rows, month)
    assert {r["claim"] for r in pool} == {"3.2", "2025"}
    assert audit_sample.sample(rows, month, 1, None) == audit_sample.sample(rows, month, 1, None)
    out = tmp_path / "audits"
    args = ["--month", month, "--log", str(ws / "log.csv"), "--out-dir", str(out)]
    assert audit_sample.main(args) == 0
    written = claimslog.read_csv(out / f"{month}.csv")
    assert len(written) == 2 and written[0]["hand_verdict"] == ""
    assert audit_sample.main(args) == 1  # never redrawn


def test_report_audit_rate(tmp_path):
    d = tmp_path / "audits"
    claimslog.append_csv(d / "2026-12.csv", claimslog.AUDIT_FIELDS,
                         [{"hand_verdict": "CORRECT"}, {"hand_verdict": "WRONG"}, {}])
    assert claims_report.audits(d)["2026-12"] == {"sampled": 3, "audited": 2, "missed": 1}


# ---------------------------------------------------------------- regression

def fake_loader(series_id):
    if series_id == "MISSING":
        raise NotPinned("not pinned")
    df = pd.DataFrame({"period": ["2001", "2002", "2003"], "value": [100.0, 110.0, 121.0]})
    df.attrs["frequency"] = "A"
    return df


Q = {"question": "q", "series_id": "S", "transform": "yoy_pct", "period": "latest", "expect": "value"}


def test_regression_expected_and_scoring():
    status, exp, period, _ = regression.expected(Q, fake_loader)
    assert (status, period) == ("READY", "2003") and exp == pytest.approx(10.0)
    assert regression.score(Q, 10.0, exp) == "PASS"
    assert regression.score(Q, 10.2, exp) == "FAIL"
    assert regression.score(Q, "UNAVAILABLE", exp) == "FAIL"
    beyond = {**Q, "transform": "level", "period": "latest+1", "expect": "unavailable"}
    assert regression.expected(beyond, fake_loader)[1] == "UNAVAILABLE"
    assert regression.score(beyond, "unavailable", "UNAVAILABLE") == "PASS"
    assert regression.score(beyond, 133.1, "UNAVAILABLE") == "FAIL"  # estimating = hallucinating
    assert regression.expected({**Q, "series_id": "MISSING"}, fake_loader)[0] == "BLOCKED"


def test_repo_questions_are_well_formed():
    from datalayer.registry import load_registry
    reg = load_registry()
    for qid, q in regression.load_questions().items():
        assert q["series_id"] in reg, f"{qid}: unknown series {q['series_id']}"


# ---------------------------------------------------------------- repo gates

def test_log_files_have_expected_headers():
    for path, fields in ((claimslog.LOG, claimslog.LOG_FIELDS),
                         (claimslog.REGRESSION_LOG, claimslog.REGRESSION_FIELDS)):
        with path.open(newline="", encoding="utf-8") as f:
            assert tuple(next(csv.reader(f))) == fields, path
    for row in claimslog.read_csv(claimslog.LOG):
        assert row["linter_verdict"] in claimslog.LINTER_VERDICTS
        assert row["verifier_verdict"] in claimslog.VERIFIER_VERDICTS
    for f in claimslog.AUDITS.glob("*.csv"):
        for row in claimslog.read_csv(f):
            assert row["hand_verdict"] in claimslog.HAND_VERDICTS, f


def test_every_note_version_is_in_the_claims_log():
    """Each note in notes/ must have been logged (scripts/log_claims.py) in its current form."""
    sys.path.insert(0, str(ROOT / "tests"))
    import claim_linter as cl
    logged = {(r["note"], r["note_sha256"]) for r in claimslog.read_csv(claimslog.LOG)}
    missing = []
    for note in cl.collect_notes([ROOT / "notes"], ROOT / "notes" / "evidence"):
        key = (note.relative_to(ROOT).as_posix(), claimslog.sha256_file(note))
        if key not in logged:
            missing.append(key[0])
    assert not missing, ("not in claims/claims_log.csv in their current version; run "
                         f"scripts/log_claims.py notes/ --model <model>: {missing}")

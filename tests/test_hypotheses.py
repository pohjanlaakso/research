"""Tests for the hypothesis registry checks (scripts/check_hypotheses.py) and the Holm
adjustment (scripts/family_pvalues.py). Each test builds a throwaway git repo; the
series IDs and values are made up."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_hypotheses as ch  # noqa: E402
from family_pvalues import holm  # noqa: E402

SERIES = '[series.X_Q]\nvintage = "2001-01-01"\nsha256 = "ab"\n[series.Y_Q]\nvintage = ""\n'


def hyp(hid="H-0001", **over):
    f = dict(id=hid, title="t", registered="2001-01-01", status="registered",
             statement="s", prediction="p", series=["X_Q"], sample="2000Q1-2001Q4",
             transforms="log", test="OLS", decision_rule="p < alpha", alpha=0.05,
             family="f")
    f.update(over)
    amend = f.pop("amendments", [])
    body = []
    for k, v in f.items():
        if isinstance(v, str):
            body.append(f'{k} = "{v}"')
        elif isinstance(v, list):
            body.append(f"{k} = [" + ", ".join(f'"{x}"' for x in v) + "]")
        else:
            body.append(f"{k} = {v}")
    for a in amend:
        body.append("[[amendments]]")
        body += [f'date = "{a["date"]}"', f'reason = "{a["reason"]}"',
                 "fields = [" + ", ".join(f'"{x}"' for x in a["fields"]) + "]"]
    return "+++\n" + "\n".join(body) + "\n+++\n\n# body\n"


def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "series.toml").write_text(SERIES)
    (tmp_path / "hypotheses").mkdir()
    (tmp_path / "analysis").mkdir()
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.invalid")
    git(tmp_path, "config", "user.name", "t")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "init")
    return tmp_path


def commit(repo, files, msg="c"):
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", msg)


H1 = "hypotheses/H-0001-x.md"
A1 = "analysis/H-0001.py"


def test_parse_and_validate_ok(repo):
    commit(repo, {H1: hyp()})
    assert ch.check(repo) == []


def test_missing_field_and_unpinned_series(repo):
    commit(repo, {H1: hyp(statement="", series=["Y_Q"])})
    errs = " ".join(ch.check(repo))
    assert "'statement' is empty" in errs and "not pinned" in errs


def test_id_must_match_file_name(repo):
    commit(repo, {H1: hyp(hid="H-0002")})
    assert any("does not match" in e for e in ch.check(repo))


def test_register_then_test_in_two_prs_passes(repo):
    commit(repo, {H1: hyp()}, "register")
    git(repo, "checkout", "-qb", "pr")
    commit(repo, {A1: "print(1)\n", H1: hyp(status="tested")}, "test")
    assert ch.check(repo, base="main") == []


def test_analysis_in_same_pr_as_registration_fails(repo):
    git(repo, "checkout", "-qb", "pr")
    commit(repo, {H1: hyp()}, "register")
    commit(repo, {A1: "print(1)\n"}, "test")
    errs = ch.check(repo, base="main")
    assert any("not on main yet" in e for e in errs)


def test_history_order_on_main(repo):
    commit(repo, {H1: hyp(), A1: "print(1)\n"}, "both at once")
    errs = ch.check(repo)
    assert any("same or an earlier main commit" in e for e in errs)


def test_frozen_field_change_needs_amendment(repo):
    commit(repo, {H1: hyp()})
    git(repo, "checkout", "-qb", "pr")
    commit(repo, {H1: hyp(sample="1990Q1-2001Q4")})
    assert any("without a new [[amendments]]" in e for e in ch.check(repo, base="main"))
    commit(repo, {H1: hyp(sample="1990Q1-2001Q4", amendments=[
        {"date": "2001-02-01", "reason": "r", "fields": ["sample"]}])})
    assert ch.check(repo, base="main") == []


def test_amendments_append_only_and_no_delete(repo):
    a = {"date": "2001-02-01", "reason": "r", "fields": ["sample"]}
    commit(repo, {H1: hyp(sample="z", amendments=[a])})
    git(repo, "checkout", "-qb", "pr")
    commit(repo, {H1: hyp(sample="z", amendments=[dict(a, reason="other")])})
    assert any("append-only" in e for e in ch.check(repo, base="main"))
    (repo / H1).unlink()
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "rm")
    assert any("withdrawn" in e for e in ch.check(repo, base="main"))


def test_results_only_registered_series(repo):
    commit(repo, {H1: hyp()}, "register")
    commit(repo, {A1: "", "results/results.json":
                  '{"results": {"r": {"series_id": "X_Q+Z_Q", "produced_by": "analysis/H-0001.py"}}}'})
    assert any("not registered in H-0001" in e for e in ch.check(repo, history=False))


def test_tested_status_needs_analysis(repo):
    commit(repo, {H1: hyp(status="tested")})
    assert any("no analysis/H-0001" in e for e in ch.check(repo))


def test_holm():
    adj = holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj["a"] == pytest.approx(0.03)
    assert adj["c"] == pytest.approx(0.06)
    assert adj["b"] == pytest.approx(0.06)  # monotone: never below the previous step
    assert holm({"a": 0.6, "b": 0.7})["a"] == 1.0

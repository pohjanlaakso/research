"""Tests for scripts/code_review.py on a throwaway git repository."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import code_review as cr  # noqa: E402


def sh(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    sh(r, "init", "-q", "-b", "main")
    sh(r, "config", "user.email", "t@example.com")
    sh(r, "config", "user.name", "t")
    (r / "m.py").write_text("def f(x):\n    return x + 1\n")
    (r / "notes.md").write_text("prose\n")
    sh(r, "add", ".")
    sh(r, "commit", "-qm", "base")
    sh(r, "checkout", "-qb", "feature")
    (r / "m.py").write_text("def f(x):\n    return x - 1\n")
    (r / "data").mkdir()
    (r / "data" / "x.py").write_text("ignored = 1\n")
    (r / "notes.md").write_text("changed prose\n")
    agent = tmp_path / "agent.md"
    agent.write_text("instructions v1\n")
    return r, agent


def reply(findings=(), files=("m.py",)):
    return {"files_reviewed": list(files), "findings": list(findings), "summary": "s"}


BLOCKER = {"id": "F1", "severity": "blocker", "category": "math", "file": "m.py", "line": 2,
           "issue": "sign flipped", "evidence": "return x - 1"}


def record(repo, agent, store, rep, dismissed=None):
    """What cmd_record writes, without touching the real repository paths."""
    _, paths = cr.changed("main", root=repo)
    rec = {"fingerprint": cr.fingerprint(paths, root=repo, agent=agent), "files": paths,
           "model": "m", "reviewed_at_utc": "t", "summary": "s", "reply": rep,
           "findings": cr.check_reply(rep, paths, root=repo), "dismissed": dismissed or {}}
    store.mkdir(exist_ok=True)
    (store / f"{rec['fingerprint'][:16]}.json").write_text(json.dumps(rec))
    return rec


def test_scope_is_code_only_and_excludes_data(repo):
    r, _ = repo
    _, paths = cr.changed("main", root=r)
    assert paths == ["m.py"]


def test_verify_missing_then_ok_then_stale_after_edit(repo, tmp_path):
    r, agent = repo
    store = tmp_path / "store"
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "MISSING"
    record(r, agent, store, reply())
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "OK"
    (r / "m.py").write_text("def f(x):\n    return x * 2\n")
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "MISSING"


def test_changing_reviewer_instructions_invalidates_review(repo, tmp_path):
    r, agent = repo
    store = tmp_path / "store"
    record(r, agent, store, reply())
    agent.write_text("instructions v2\n")
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "MISSING"


def test_open_blocker_fails_and_dismissal_passes(repo, tmp_path):
    r, agent = repo
    store = tmp_path / "store"
    record(r, agent, store, reply([BLOCKER]))
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "FAILING"
    record(r, agent, store, reply([BLOCKER]), dismissed={"F1": "intended: spec says x - 1"})
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "OK"


def test_finding_with_fabricated_evidence_is_not_counted(repo):
    r, _ = repo
    fake = dict(BLOCKER, evidence="return x / 0")
    (f,) = cr.check_reply(reply([fake]), ["m.py"], root=r)
    assert not f["valid"] and "not found" in f["why"]


def test_reply_must_cover_every_file_in_scope(repo):
    r, _ = repo
    with pytest.raises(cr.SetupError, match="does not cover"):
        cr.check_reply(reply(files=()), ["m.py"], root=r)


def test_bad_severity_is_rejected(repo):
    r, _ = repo
    with pytest.raises(cr.SetupError, match="severity"):
        cr.check_reply(reply([dict(BLOCKER, severity="critical")]), ["m.py"], root=r)


def test_no_code_change_needs_no_review(repo, tmp_path):
    r, agent = repo
    sh(r, "checkout", "-q", "--", ".")
    (r / "m.py").write_text("def f(x):\n    return x + 1\n")
    shutil.rmtree(r / "data")
    assert cr.verify("main", tmp_path / "store", root=r, agent=agent)["status"] == "OK"


# ---- through the command line (cmd_prepare / cmd_record / cmd_verify) -------------------

def commit_all(repo):
    sh(repo, "add", "-A")
    sh(repo, "commit", "-qm", "wip")


def cli(repo, agent, store, *args):
    return cr.main(["--base", "main", "--store", str(store), "--root", str(repo),
                    "--agent", str(agent), *args])


def test_prepare_lists_scope_and_diff(repo, tmp_path):
    r, agent = repo
    out = tmp_path / "req.md"
    assert cli(r, agent, tmp_path / "s", "prepare", "--out", str(out)) == 0
    text = out.read_text()
    assert "- m.py" in text and "-    return x + 1" in text and "+    return x - 1" in text
    assert "data/x.py" not in text and "notes.md" not in text


def test_record_then_verify_with_dismissal_via_cli(repo, tmp_path):
    r, agent = repo
    store, rep = tmp_path / "s", tmp_path / "reply.json"
    rep.write_text(json.dumps(reply([BLOCKER])))
    commit_all(r)
    req = tmp_path / "req.md"
    cli(r, agent, store, "prepare", "--out", str(req))
    assert cli(r, agent, store, "record", str(rep), "--request", str(req), "--model", "m") == 1
    assert cli(r, agent, store, "verify") == 1
    assert cli(r, agent, store, "record", str(rep), "--request", str(req), "--model", "m",
               "--dismiss", "F1", "spec says x - 1") == 0
    assert cli(r, agent, store, "verify") == 0
    assert "spec says x - 1" in next(store.glob("*.md")).read_text()


@pytest.mark.parametrize("dismiss", [["F9", "no such finding"], ["F1", "  "]])
def test_record_rejects_unknown_or_unexplained_dismissal(repo, tmp_path, dismiss):
    r, agent = repo
    rep, req = tmp_path / "reply.json", tmp_path / "req.md"
    rep.write_text(json.dumps(reply([BLOCKER])))
    commit_all(r)
    cli(r, agent, tmp_path / "s", "prepare", "--out", str(req))
    assert cli(r, agent, tmp_path / "s", "record", str(rep), "--request", str(req),
               "--model", "m", "--dismiss", *dismiss) == 2


def test_record_refuses_a_review_of_code_that_changed_after_prepare(repo, tmp_path):
    r, agent = repo
    rep, req, store = tmp_path / "reply.json", tmp_path / "req.md", tmp_path / "s"
    rep.write_text(json.dumps(reply()))
    cli(r, agent, store, "prepare", "--out", str(req))
    (r / "m.py").write_text("def f(x):\n    return x * 3\n")
    commit_all(r)
    assert cli(r, agent, store, "record", str(rep), "--request", str(req), "--model", "m") == 2
    assert not store.exists() or not list(store.glob("*.json"))


def test_too_short_evidence_is_not_counted(repo):
    r, _ = repo
    (f,) = cr.check_reply(reply([dict(BLOCKER, evidence="x -")]), ["m.py"], root=r)
    assert not f["valid"] and "shorter" in f["why"]


def test_tampered_record_is_stale(repo, tmp_path):
    r, agent = repo
    store = tmp_path / "s"
    rec = record(r, agent, store, reply())
    f = store / f"{rec['fingerprint'][:16]}.json"
    f.write_text(json.dumps(dict(rec, fingerprint="0" * 64)))
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "STALE"


def test_deleted_code_file_is_in_scope(repo, tmp_path):
    r, agent = repo
    (r / "m.py").unlink()
    _, paths = cr.changed("main", root=r)
    assert paths == ["m.py"]
    (f,) = cr.check_reply(reply([BLOCKER]), paths, root=r)
    assert not f["valid"] and f["why"] == "file does not exist"


def test_head_mode_checks_the_commit_not_the_working_tree(repo, tmp_path):
    # CI passes the PR head: a review recorded for the committed code stays valid even
    # though the checkout (here: the working tree) differs.
    r, agent = repo
    shutil.rmtree(r / "data")
    (r / "notes.md").write_text("prose\n")
    sh(r, "add", "-A")
    sh(r, "commit", "-qm", "change")
    store = tmp_path / "s"
    record(r, agent, store, reply())
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=r, capture_output=True,
                          text=True).stdout.strip()
    (r / "m.py").write_text("def f(x):\n    return 0\n")    # uncommitted edit
    assert cr.verify("main", store, root=r, agent=agent)["status"] == "MISSING"
    assert cr.verify("main", store, root=r, agent=agent, head=head)["status"] == "OK"


def test_record_refuses_uncommitted_code(repo, tmp_path):
    r, agent = repo
    rep, req, store = tmp_path / "reply.json", tmp_path / "req.md", tmp_path / "s"
    rep.write_text(json.dumps(reply()))
    cli(r, agent, store, "prepare", "--out", str(req))   # m.py edited, not committed
    assert cli(r, agent, store, "record", str(rep), "--request", str(req), "--model", "m") == 2
    assert cr.uncommitted(["m.py"], root=r) == ["m.py"]


@pytest.mark.parametrize("bad", [{"files_reviewed": "m.py"}, {"findings": {"F1": 1}},
                                 {"summary": None}])
def test_malformed_reply_is_rejected(repo, bad):
    r, _ = repo
    with pytest.raises(cr.SetupError, match="must be"):
        cr.check_reply(dict(reply(), **bad), ["m.py"], root=r)

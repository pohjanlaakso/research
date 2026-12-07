"""Unit tests for tests/claim_linter.py, on synthetic fixtures only.

The fixture values below are made up to exercise the linter; they are not data.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import claim_linter as cl  # noqa: E402

SCRIPT = "tests/test_claim_linter.py"  # any existing file works as produced_by


def entry(value, **kw):
    e = {"value": value, "series_id": "TEST.SERIES", "vintage": "2026-11-30",
         "units": "percent", "transform": "yoy", "produced_by": SCRIPT}
    e.update(kw)
    return e


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "notes" / "evidence").mkdir(parents=True)
    (tmp_path / "results").mkdir()

    def make(note, results, evidence=None):
        (tmp_path / "results" / "results.json").write_text(json.dumps({"results": results}))
        (tmp_path / "notes" / "draft.md").write_text(note)
        if evidence is not None:
            (tmp_path / "notes" / "evidence" / "src.md").write_text(evidence)
        return [
            str(tmp_path / "notes"),
            "--results", str(tmp_path / "results" / "results.json"),
            "--evidence", str(tmp_path / "notes" / "evidence"),
        ]
    return make


def test_matching_number_passes(repo, capsys):
    args = repo("[OBS] Exports grew 3.2%.\n", {"x": entry(3.2147)})
    assert cl.main(args) == 0


def test_unbacked_number_fails(repo, capsys):
    args = repo("[OBS] Exports grew 4.1%.\n", {"x": entry(3.2147)})
    assert cl.main(args) == 1
    out = capsys.readouterr().out
    assert "draft.md:1: [number] '4.1'" in out
    assert "nearest artifact: x" in out


def test_wrong_rounding_fails(repo):
    # 3.2147 rounds to 3.21, not 3.22
    args = repo("[OBS] Growth was 3.22%.\n", {"x": entry(3.2147)})
    assert cl.main(args) == 1


def test_sign_ignored_and_thousands_separator(repo):
    args = repo("[OBS] Imports fell 0.4% to 1,234.5 million euros.\n",
                {"a": entry(-0.4), "b": entry(1234.5, units="EUR mn")})
    assert cl.main(args) == 0


def test_scale_word(repo):
    args = repo("[OBS] Turnover reached 1.2 million.\n", {"a": entry(1_234_000, units="EUR")})
    assert cl.main(args) == 0


def test_code_urls_lists_and_identifiers_ignored(repo):
    note = (
        "# 2. Results\n\n"
        "1. In Q3 the G7 and HS6 lines `CPI_2015=100` were flat.\n"
        "```python\nx = 42\n```\n"
        "<!-- 99 -->\n"
    )
    assert cl.main(repo(note, {})) == 0


def test_year_must_be_backed(repo):
    assert cl.main(repo("[OBS] Since 2019 trade slowed.\n", {})) == 1
    assert cl.main(repo("[OBS] Since 2019 trade slowed.\n",
                        {"x": entry(1.0, period="2019-2025")})) == 0
    assert cl.main(repo("[OBS] Since 2019 trade slowed by 1.5 pp.\n",
                        {"x": entry(1.0, period="2019-2025")})) == 1
    assert cl.main(repo("[OBS] Since 2019 trade slowed by 1.0 pp.\n",
                        {"x": entry(1.0, period="2019-2025")})) == 0


def test_iso_date_must_be_backed(repo):
    assert cl.main(repo("[OBS] Data as of 2026-11-30.\n", {"x": entry(0.0)})) == 0  # vintage
    assert cl.main(repo("[OBS] Data as of 2026-10-31.\n", {"x": entry(0.0)})) == 1


def test_citation_requires_evidence_quote(repo, capsys):
    note = "[OBS] WTO says so ([source](https://example.org/report)).\n"
    assert cl.main(repo(note, {})) == 1
    assert "[citation]" in capsys.readouterr().out

    no_quote = "Source: https://example.org/report\nRetrieved: 2026-12-07\n"
    assert cl.main(repo(note, {}, no_quote)) == 1

    good = no_quote + "\n> The verbatim sentence from the page.\n"
    assert cl.main(repo(note, {}, good)) == 0


def test_evidence_dir_is_not_linted(repo, tmp_path):
    ev = "Source: https://example.org/r\nRetrieved: 2026-12-07\n> Exports rose 9.9%.\n"
    assert cl.main(repo("No numbers here.\n", {}, ev)) == 0


def test_schema_requires_metadata(repo, capsys):
    bad = {"x": {"value": 3.2, "produced_by": SCRIPT}}
    assert cl.main(repo("[OBS] Growth was 3.2%.\n", bad)) == 2
    err = capsys.readouterr().err
    assert "series_id" in err and "vintage" in err and "units" in err and "transform" in err


def test_schema_requires_existing_script(repo, capsys):
    bad = {"x": entry(3.2, produced_by="analysis/does_not_exist.py")}
    assert cl.main(repo("[OBS] Growth was 3.2%.\n", bad)) == 2
    assert "does not exist" in capsys.readouterr().err


def test_repo_notes_pass():
    """The real notes/ directory must pass, so the suite fails on unbacked claims."""
    root = Path(__file__).resolve().parent.parent
    assert cl.main([str(root / "notes")]) == 0


# ---- labels (observed data / model output / interpretation) ---------------

def test_unlabelled_claim_fails(repo, capsys):
    assert cl.main(repo("Exports grew 3.2%.\n", {"x": entry(3.2147)})) == 1
    assert "[label] '3.2'" in capsys.readouterr().out


def test_label_scope_is_the_block(repo):
    res = {"x": entry(3.2147), "y": entry(1.1, kind="model")}
    ok = ("[OBS] Exports grew 3.2%. [MODEL] The model projects 1.1%.\n\n"
          "- [INTERP] The 3.2% rise looks cyclical.\n"
          "- [OBS] Again 3.2%.\n\n"
          "## Exports 3.2 heading numbers need backing but no label\n\n"
          "[OBS] Table caption\n| a | b |\n|---|---|\n| x | 3.2 |\n")
    assert cl.main(repo(ok, res)) == 0
    # a label does not carry over a blank line, or into the next list item
    assert cl.main(repo("[OBS] Exports grew.\n\nThey grew 3.2%.\n", res)) == 1
    assert cl.main(repo("- [OBS] Exports grew.\n- They grew 3.2%.\n", res)) == 1


def test_model_output_labelled_as_observed_fails(repo, capsys):
    res = {"y": entry(1.1, kind="model")}
    assert cl.main(repo("[OBS] Growth will be 1.1%.\n", res)) == 1
    assert "labelled [OBS] but y is model output" in capsys.readouterr().out
    assert cl.main(repo("[MODEL] Growth will be 1.1%.\n", res)) == 0
    # the same value also backed by observed data is fine under [OBS]
    assert cl.main(repo("[OBS] Growth was 1.1%.\n", {**res, "x": entry(1.1)})) == 0


def test_front_matter_and_comments_are_not_prose(repo):
    note = "---\ntitle: Q\nvintage: 2026-12-02\n---\n<!-- 77 -->\n[OBS] Exports grew 3.2%.\n"
    assert cl.main(repo(note, {"x": entry(3.2147)})) == 0

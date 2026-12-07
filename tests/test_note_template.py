"""The note template must be linter-clean when empty, and enforce labels once filled.

Values are synthetic fixtures, not data.
"""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import claim_linter as cl  # noqa: E402

spec = importlib.util.spec_from_file_location("new_note", ROOT / "scripts" / "new_note.py")
new_note = importlib.util.module_from_spec(spec)
spec.loader.exec_module(new_note)


def lint(tmp_path, text, results):
    notes = tmp_path / "notes"
    (notes / "evidence").mkdir(parents=True, exist_ok=True)
    (notes / "n.md").write_text(text)
    (tmp_path / "r.json").write_text(json.dumps({"results": results}))
    return cl.main([str(notes), "--results", str(tmp_path / "r.json"),
                    "--evidence", str(notes / "evidence")])


def entry(v, kind):
    return {"value": v, "series_id": "S", "vintage": "2026-11-30", "units": "percent",
            "transform": "yoy_pct", "period": "2025", "produced_by": "scripts/new_note.py",
            "kind": kind}


def test_template_has_all_sections_and_labels():
    t = new_note.TEMPLATE.read_text()
    for h in ("## Question", "## Data", "## Model output", "## Interpretation",
              "## Data gaps", "## Sources"):
        assert h in t
    for label in ("[OBS]", "[MODEL]", "[INTERP]"):
        assert label in t


def test_fresh_note_is_lint_clean(tmp_path):
    # the creation date in front matter must not count as a claim
    text = new_note.render("Trade note", "What happened to exports?", "someone", "2026-12-07")
    assert lint(tmp_path, text, {}) == 0


def test_filled_note_is_checked(tmp_path):
    text = new_note.render("T", "Q", "a", "2026-12-07")
    res = {"g": entry(3.2147, "observed"), "f": entry(1.1, "model")}
    good = (text.replace("- [OBS] ...", "- [OBS] Exports grew 3.2% in 2025.")
                .replace("- [MODEL] ...", "- [MODEL] The model projects 1.1%.")
                .replace("- [INTERP] ...", "- [INTERP] Growth slows from 3.2% to 1.1%."))
    assert lint(tmp_path, good, res) == 0
    swapped = good.replace("- [MODEL] The model projects", "- [OBS] Exports will grow")
    assert lint(tmp_path, swapped, res) == 1
    unlabelled = good.replace("- [OBS] Exports grew", "- Exports grew")
    assert lint(tmp_path, unlabelled, res) == 1


def test_new_note_script(tmp_path):
    assert new_note.main(["Finnish exports", "--notes-dir", str(tmp_path)]) == 0
    files = list(tmp_path.glob("*-finnish-exports.md"))
    assert len(files) == 1
    assert new_note.main(["Finnish exports", "--notes-dir", str(tmp_path)]) == 1

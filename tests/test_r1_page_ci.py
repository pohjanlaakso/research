"""The report page's reading of saved CI recompute output (forecasts/competition/r1_page.py)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "forecasts" / "competition"))
import r1_page as P  # noqa: E402


def test_describe_mismatches_sorts_rows_into_models_named_values_and_other_ids():
    rows = ["comp.r1.expanding.FI_EXP_VOL_SA.FINAL.medium.ratio",
            "comp.r1.rolling.FI_IMP_VAL_SA.C3.nowcast.mase",
            "comp.r1.expanding.settings.b1_opt_failed",
            "comp.r1.rolling.summary.live_bench_share_pct",
            "H-0072.p_value"]
    d = P.describe_mismatches(rows)
    assert d.startswith("figures of C3, the combination")          # registry order, FINAL named
    assert "<code>b1_opt_failed</code>" in d and "<code>live_bench_share_pct</code>" in d
    assert "<code>H-0072.p_value</code>" in d
    assert P.describe_mismatches([]) == ""


def test_describe_mismatches_escapes_ids():
    assert "&lt;x&gt;" in P.describe_mismatches(["odd.<x>"])


def test_latest_ci_run_reads_the_last_block_and_checks_its_count(tmp_path, monkeypatch):
    f = tmp_path / "ci_recompute_runs.md"
    f.write_text("Run: https://x/runs/1\n> 9 result(s), 1 failing; 0 logged claim(s), 0 failing.\n"
                 "> | comp.r1.expanding.T.E1.a | MISMATCH |\n\n"
                 "Run: https://x/runs/2 (head abc)\n> 9 result(s), 1 failing; 0 logged claim(s), 0 failing.\n"
                 "> | comp.r1.expanding.T.C3.a | MISMATCH |\n")
    monkeypatch.setattr(P, "__file__", str(tmp_path / "r1_page.py"))
    url, note, n, rows = P.latest_ci_run()
    assert url == "https://x/runs/2" and note == "(head abc)" and n["E1"] == 0
    assert rows == ["comp.r1.expanding.T.C3.a"]
    f.write_text("Run: https://x/runs/3\n> 9 result(s), 2 failing; 0 logged claim(s), 0 failing.\n"
                 "> | comp.r1.expanding.T.C3.a | MISMATCH |\n")
    with pytest.raises(SystemExit, match="2 failing but 1"):
        P.latest_ci_run()


def test_latest_ci_run_counts_only_failing_result_rows_and_finds_e1(tmp_path, monkeypatch):
    f = tmp_path / "ci_recompute_runs.md"
    f.write_text("Run: https://x/runs/4\n> 9 result(s), 2 failing; 1 logged claim(s), 1 failing.\n"
                 "> | id | status |\n"
                 "> | comp.r1.expanding.T.E1.a | MISMATCH |\n"
                 "> | comp.r1.expanding.T.B1.a | OK |\n"
                 "> | notes/x.md:3 | MISMATCH |\n"
                 "> | H-0001.p_value | NOT_REPRODUCED |\n")
    monkeypatch.setattr(P, "__file__", str(tmp_path / "r1_page.py"))
    url, note, n, rows = P.latest_ci_run()
    assert rows == ["comp.r1.expanding.T.E1.a", "H-0001.p_value"] and n["E1"] == 1 and note == ""


def test_ci_runs_keeps_only_failing_result_rows_per_run(tmp_path, monkeypatch):
    f = tmp_path / "ci_recompute_runs.md"
    f.write_text("Run: https://x/runs/5\n> | comp.r1.expanding.T.E1.a | OK |\n"
                 "> | comp.r1.expanding.T.C3.a | MISMATCH |\n\n"
                 "Run: https://x/runs/6\n> | comp.r1.expanding.T.E1.b | UNREPRODUCIBLE |\n")
    monkeypatch.setattr(P, "__file__", str(tmp_path / "r1_page.py"))
    assert P.ci_runs() == {"https://x/runs/5": ["comp.r1.expanding.T.C3.a"],
                           "https://x/runs/6": ["comp.r1.expanding.T.E1.b"]}

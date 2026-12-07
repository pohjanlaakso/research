"""Shared definitions for the claims log, audits and regression log (CSV files in claims/)."""
from __future__ import annotations

import csv
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "claims" / "claims_log.csv"
AUDITS = ROOT / "claims" / "audits"
REGRESSION_LOG = ROOT / "claims" / "regression_log.csv"

LOG_FIELDS = ("run_id", "logged_at_utc", "model", "note", "note_sha256", "line", "kind",
              "claim", "label", "backing", "linter_verdict", "verifier_verdict", "verifier_why")
LINTER_VERDICTS = ("OK", "UNBACKED", "UNLABELLED", "MISLABELLED", "n/a")
VERIFIER_VERDICTS = ("OK", "MISMATCH", "UNBACKED", "MISLABELLED", "not_run", "not_reviewed")
AUDIT_FIELDS = LOG_FIELDS + ("hand_verdict", "source_checked", "auditor", "audit_comment")
HAND_VERDICTS = ("", "CORRECT", "WRONG", "UNSUPPORTED")
REGRESSION_FIELDS = ("run_at_utc", "model", "prompt_version", "qid", "expected", "answer",
                     "verdict", "detail")


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def append_csv(path: Path, fields: tuple[str, ...], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def failed(row: dict) -> bool:
    """A claim fails if the linter or the verifier rejected it."""
    return (row["linter_verdict"] not in ("OK", "n/a")
            or row["verifier_verdict"] in ("MISMATCH", "UNBACKED", "MISLABELLED"))

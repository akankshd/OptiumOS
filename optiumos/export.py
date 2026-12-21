"""Writes the JSON files the web report reads."""

import json
from pathlib import Path

from optiumos import ranker
from optiumos.analyze import RankedFix

RESULTS = Path("results")
MAX_HUNK_CHARS = 20_000


def write_json(name: str, data: dict) -> Path:
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / name
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    return path


def read_json(name: str) -> dict | None:
    path = RESULTS / name
    return json.loads(path.read_text()) if path.exists() else None


def severity(signals: dict[str, bool]) -> str:
    if signals["cve"]:
        return "security"
    if signals["serious_bug"] or signals["crash_report"]:
        return "serious"
    return "normal"


def fix_record(fix: RankedFix, rank: int, subsystem: list[str], weights: dict) -> dict:
    area = next((p for p in subsystem for f in fix.files if f.startswith(p)), subsystem[0])
    return {
        "rank": rank,
        "sha": fix.commit.sha,
        "subject": fix.commit.subject,
        "author": fix.commit.author,
        "date": fix.commit.date,
        "message": fix.commit.message,
        "reason": fix.reason,
        "subsystem": area,
        "severity": severity(fix.signals),
        "cve": fix.cve,
        "score": fix.score,
        "breakdown": ranker.breakdown(fix.signals, weights),
        "status": fix.result.status,
        "error": fix.result.message if fix.result.status == "error" else "",
        "files": fix.files,
        "changed_lines": fix.changed_lines,
        "conflict_files": fix.result.files,
        "hunks": {name: text[:MAX_HUNK_CHARS] for name, text in fix.result.hunks.items()},
        "prerequisites": fix.prerequisites,
    }

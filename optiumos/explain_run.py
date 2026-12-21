"""Collects conflicts to explain, and compares the answers with what engineers did.

Collecting needs the kernel history. Explaining only needs the collected file and an API key.
"""

import sys
from datetime import UTC, datetime

from optiumos import explainer, gitrepo, replay
from optiumos.analyze import RankedFix
from optiumos.config import Config
from optiumos.explainer import LABEL, Explainer, ExplainerError
from optiumos.history import History

CURRENT = 5
SOLVED_AFTER_CUTOFF = 10
SOLVED_BEFORE_CUTOFF = 5


def after_cutoff(date: str, cutoff: str) -> bool:
    return datetime.fromisoformat(date) > datetime.fromisoformat(cutoff).replace(tzinfo=UTC)


def collect(config: Config, history: History, current: list[RankedFix], dates: list) -> list[dict]:
    """Pick today's most urgent conflicts, plus past ones that engineers later solved."""
    conflicts = [f for f in current if f.result.status == "conflict"][:CURRENT]
    records = [
        {**describe(history, history.target_tip, fix), "kind": "current"} for fix in conflicts
    ]
    room = {True: SOLVED_AFTER_CUTOFF, False: SOLVED_BEFORE_CUTOFF}
    seen = set()
    for when in reversed(dates):
        _, fixes, backports = replay.replay_date(config, history, when)
        for fix in fixes:
            sha = fix.commit.sha
            if fix.result.status != "conflict" or sha not in backports or sha in seen:
                continue
            newer = after_cutoff(fix.commit.date, config.llm["training_cutoff"])
            if not room[newer]:
                continue
            room[newer] -= 1
            seen.add(sha)
            engineer = backports[sha].target_commit
            original_diff, engineer_diff = (
                gitrepo.run_git(
                    "show", "--format=", "--no-renames", c, repo=history.repo, download=True
                )
                for c in (sha, engineer)
            )
            records.append(
                {
                    **describe(history, history.target_at(when), fix),
                    "kind": "replay",
                    "replay_date": when.date().isoformat(),
                    "engineer_commit": engineer,
                    "engineer_diff": engineer_diff,
                    "original_similarity": replay.similarity(original_diff, engineer_diff),
                }
            )
    return records


def describe(history: History, target: str, fix: RankedFix) -> dict:
    files = explainer.read_target_files(history.repo, target, fix)
    return {
        "sha": fix.commit.sha,
        "subject": fix.commit.subject,
        "fix_date": fix.commit.date,
        "target_sha": target,
        "prompt": explainer.build_prompt(history.repo, fix, files),
        "target_files": files,
    }


def explain(engine: Explainer, conflicts: list[dict]) -> list[dict]:
    records = []
    for conflict in conflicts:
        print(f"Explaining {conflict['sha'][:12]} {conflict['subject']}", file=sys.stderr)
        try:
            answer = engine.explain(conflict["prompt"], conflict["target_files"])
        except ExplainerError as error:
            answer = {"label": LABEL, "model": engine.provider.name, "error": str(error)}
        if answer is None:
            print("Spending cap reached, stopping", file=sys.stderr)
            break
        hidden = ("prompt", "target_files", "engineer_diff")
        record = {k: v for k, v in conflict.items() if k not in hidden} | answer
        if answer.get("suggested_change") and "engineer_diff" in conflict:
            record["similarity"] = replay.similarity(
                answer["suggested_change"], conflict["engineer_diff"]
            )
        records.append(record)
    return records


def summarize_group(records: list[dict]) -> dict:
    answered = [r for r in records if "error" not in r]
    diffs = [r for r in answered if r["suggested_change"]]
    compared = [r for r in records if "similarity" in r]
    return {
        "conflicts": len(records),
        "valid_answers": len(answered),
        "suggested_diffs": len(diffs),
        "diffs_that_apply": sum(bool(r["diff_applies"]) for r in diffs),
        "compared_with_engineer": len(compared),
        "mean_similarity": mean([r["similarity"] for r in compared]),
        "mean_original_similarity": mean([r["original_similarity"] for r in compared]),
    }


def mean(scores: list[float]) -> float | None:
    return round(sum(scores) / len(scores), 4) if scores else None


def summarize(records: list[dict], cutoff: str) -> dict:
    """Report fixes the model may have seen in training separately from newer ones."""
    groups: dict[str, list] = {"before_training_cutoff": [], "after_training_cutoff": []}
    for record in records:
        newer = after_cutoff(record["fix_date"], cutoff)
        groups["after_training_cutoff" if newer else "before_training_cutoff"].append(record)
    return {name: summarize_group(group) for name, group in groups.items()}

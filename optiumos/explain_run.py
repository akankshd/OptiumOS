"""Chooses which conflicts to explain and compares answers with what engineers did."""

import sys
from datetime import UTC, datetime

from optiumos import gitrepo, replay
from optiumos.analyze import RankedFix
from optiumos.config import Config
from optiumos.explainer import LABEL, Explainer, ExplainerError
from optiumos.history import History


def explain_replayed(config: Config, history: History, explainer: Explainer, dates: list) -> list:
    """Explain past conflicts that engineers later solved, so answers can be compared."""
    records, seen = [], set()
    for when in reversed(dates):
        _, fixes, backports = replay.replay_date(config, history, when)
        target = history.target_at(when)
        for fix in fixes:
            solved = fix.commit.sha in backports and fix.commit.sha not in seen
            if fix.result.status != "conflict" or not solved:
                continue
            seen.add(fix.commit.sha)
            record = explain_one(explainer, target, fix)
            if record is None:
                return records
            engineer = backports[fix.commit.sha].target_commit
            if record.get("suggested_change"):
                actual = gitrepo.run_git(
                    "show", "--format=", "--no-renames", engineer, repo=history.repo, download=True
                )
                record["similarity"] = replay.similarity(record["suggested_change"], actual)
            record |= {
                "kind": "replay",
                "replay_date": when.date().isoformat(),
                "engineer_commit": engineer,
            }
            records.append(record)
    return records


def explain_current(explainer: Explainer, target: str, fixes: list[RankedFix], count: int) -> list:
    records = []
    for fix in [f for f in fixes if f.result.status == "conflict"][:count]:
        record = explain_one(explainer, target, fix)
        if record is None:
            break
        records.append({**record, "kind": "current"})
    return records


def explain_one(explainer: Explainer, target: str, fix: RankedFix) -> dict | None:
    print(f"Explaining {fix.commit.sha[:12]} {fix.commit.subject}", file=sys.stderr)
    try:
        answer = explainer.explain(target, fix)
    except ExplainerError as error:
        answer = {"label": LABEL, "model": explainer.provider.name, "error": str(error)}
    if answer is None:
        print("Spending cap reached, stopping", file=sys.stderr)
        return None
    return {
        "sha": fix.commit.sha,
        "subject": fix.commit.subject,
        "fix_date": fix.commit.date,
        "target_sha": target,
        **answer,
    }


def summarize_group(records: list[dict]) -> dict:
    answered = [r for r in records if "error" not in r]
    diffs = [r for r in answered if r["suggested_change"]]
    scores = [r["similarity"] for r in records if "similarity" in r]
    return {
        "conflicts": len(records),
        "valid_answers": len(answered),
        "suggested_diffs": len(diffs),
        "diffs_that_apply": sum(bool(r["diff_applies"]) for r in diffs),
        "compared_with_engineer": len(scores),
        "mean_similarity": round(sum(scores) / len(scores), 4) if scores else None,
    }


def summarize(records: list[dict], cutoff: str) -> dict:
    """Report fixes the model may have seen in training separately from newer ones."""
    limit = datetime.fromisoformat(cutoff).replace(tzinfo=UTC)
    groups: dict[str, list] = {"before_training_cutoff": [], "after_training_cutoff": []}
    for record in records:
        newer = datetime.fromisoformat(record["fix_date"]) > limit
        groups["after_training_cutoff" if newer else "before_training_cutoff"].append(record)
    return {name: summarize_group(group) for name, group in groups.items()}

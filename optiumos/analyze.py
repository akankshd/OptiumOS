"""Runs the finder, tester and ranker together and returns a ranked list."""

from dataclasses import dataclass

from optiumos import finder, ranker, tester
from optiumos.gitrepo import Commit
from optiumos.history import History, TargetView


@dataclass
class RankedFix:
    commit: Commit
    reason: str
    result: tester.TestResult
    files: list[str]
    changed_lines: int
    signals: dict[str, bool]
    score: float
    cve: str | None
    prerequisites: list[str]
    order: int  # position in mainline history, higher is newer


def analyze(
    history: History,
    view: TargetView,
    source_sha: str,
    cves: dict[str, str],
    weights: dict[str, float],
    after: str | None = None,
) -> tuple[list[RankedFix], list[finder.Decision]]:
    """Return the ranked missing fixes and every decision, kept or dropped."""
    decisions = finder.find(history, view, source_sha, after)
    fixes = []
    for order, decision in enumerate(d for d in decisions if d.kept):
        commit = decision.commit
        result = tester.cached_cherry_pick(history.repo, view.sha, commit.sha)
        files, changed_lines = tester.changed_files(history.repo, commit.sha)
        found = ranker.signals(commit, result.status, changed_lines, cves)
        # Conflicts may only exist because an earlier missing fix is needed first.
        prerequisites = [
            earlier.commit.sha for earlier in fixes if set(earlier.files) & set(result.files)
        ]
        fixes.append(
            RankedFix(
                commit, decision.reason, result, files, changed_lines, found,
                ranker.score(found, weights), cves.get(commit.sha), prerequisites, order,
            )
        )  # fmt: skip
    fixes = [fix for fix in fixes if fix.result.status != "already_applied"]
    fixes.sort(key=lambda fix: (-fix.score, -fix.order))
    return fixes, decisions

"""Finds fixes that are in mainline but missing from the target branch."""

from dataclasses import dataclass

from optiumos import gitrepo, parse
from optiumos.gitrepo import Commit
from optiumos.history import History, TargetView


@dataclass(frozen=True)
class Decision:
    commit: Commit
    kept: bool
    reason: str


def find(
    history: History, view: TargetView, source_sha: str, after: str | None = None
) -> list[Decision]:
    """Decide, with a reason, on every commit that has a Fixes: line.

    `after` limits the search to commits that reached mainline since that point.
    """
    reverted = find_reverted(history.source_commits_at(source_sha))
    decisions = []
    for commit in history.source_commits_at(source_sha, after):
        if parse.has_fixes_line(commit.message):
            kept, reason = decide(history, view, commit, reverted)
            decisions.append(Decision(commit, kept, reason))
    return decisions


def decide(
    history: History, view: TargetView, commit: Commit, reverted: dict[str, str]
) -> tuple[bool, str]:
    tags = parse.fixes(commit.message)
    if not tags:
        return False, "malformed Fixes: tag"

    bugs = [history.resolved[tag] for tag in tags if tag in history.resolved]
    if not bugs:
        return False, f"Fixes: hash {tags[0]} is unknown or ambiguous"

    presence = next(filter(None, (bug_presence(history, view, bug) for bug in bugs)), None)
    if presence is None:
        return False, f"buggy commit {bugs[0][:12]} is not in the target"

    copy = view.find_copy(commit, history.source_patch_ids.get(commit.sha))
    if copy:
        return False, f"target already has it as {copy[0][:12]} ({copy[1]})"
    if commit.sha in reverted:
        return False, f"later reverted by {reverted[commit.sha][:12]}"
    return True, presence


def bug_presence(history: History, view: TargetView, bug: str) -> str | None:
    if gitrepo.is_ancestor(history.repo, bug, view.sha):
        return f"buggy commit {bug[:12]} is in shared history"
    copy = view.find_copy(history.commit(bug), history.source_patch_ids.get(bug))
    if copy:
        return f"buggy commit {bug[:12]} was backported as {copy[0][:12]}"
    return None


def find_reverted(commits: list[Commit]) -> dict[str, str]:
    """Map each reverted commit to the commit that reverted it. Commits are oldest first."""
    reverted: dict[str, str] = {}
    full_hashes = {c.sha for c in commits}
    # Newest first, so a revert that was itself reverted is already known and ignored.
    for commit in reversed(commits):
        if commit.sha in reverted:
            continue
        for short in parse.reverts(commit.message):
            matches = [sha for sha in full_hashes if sha.startswith(short)]
            if len(matches) == 1:
                reverted[matches[0]] = commit.sha
    return reverted

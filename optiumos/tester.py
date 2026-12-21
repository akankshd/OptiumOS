"""Simulates cherry-picks without a working copy."""

from dataclasses import dataclass, field
from pathlib import Path

from optiumos import gitrepo


@dataclass
class TestResult:
    __test__ = False  # stops pytest treating this as a test class

    status: str  # clean, conflict, already_applied or error
    tree: str | None = None
    files: list[str] = field(default_factory=list)
    hunks: dict[str, str] = field(default_factory=dict)
    message: str = ""


def cherry_pick(repo: Path, target: str, fix: str) -> TestResult:
    """Merge the fix into the target in memory. "clean" means the text merged, no more."""
    try:
        output = gitrepo.run_git(
            "merge-tree", "--write-tree", "--name-only", "--messages",
            f"--merge-base={fix}^", target, fix,
            repo=repo, download=True, ok_codes=(0, 1),
        )  # fmt: skip
    except gitrepo.GitError as error:
        return TestResult("error", message=str(error))

    head, _, messages = output.partition("\n\n")
    tree, *files = head.splitlines()
    if files:
        hunks = {name: conflict_hunks(read_file(repo, tree, name)) for name in files}
        return TestResult("conflict", tree, files, hunks, messages.strip())
    target_tree = gitrepo.run_git("rev-parse", f"{target}^{{tree}}", repo=repo)
    return TestResult("already_applied" if tree == target_tree else "clean", tree)


def read_file(repo: Path, tree: str, name: str) -> str:
    try:
        return gitrepo.run_git("cat-file", "blob", f"{tree}:{name}", repo=repo, download=True)
    except gitrepo.GitError:
        return ""  # the file was deleted on one side


def conflict_hunks(text: str, context: int = 3) -> str:
    """Return only the conflicting regions of a merged file, with a few lines around them."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith("<<<<<<< ")]
    ends = [i for i, line in enumerate(lines) if line.startswith(">>>>>>> ")]
    regions = [
        "\n".join(lines[max(0, start - context) : end + context + 1])
        for start, end in zip(starts, ends, strict=False)
    ]
    return "\n...\n".join(regions)


def changed_files(repo: Path, commit: str) -> tuple[list[str], int]:
    """Return the files a commit touches and its number of changed lines."""
    output = gitrepo.run_git(
        "show", "--format=", "--numstat", "--no-renames", commit, repo=repo, download=True
    )
    files, changed_lines = [], 0
    for line in output.splitlines():
        added, removed, name = line.split("\t", 2)
        files.append(name)
        if added != "-":  # binary files have no line counts
            changed_lines += int(added) + int(removed)
    return files, changed_lines

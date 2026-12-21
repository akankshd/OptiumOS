"""Scores how urgent each missing fix is, using weights from the config file."""

from pathlib import Path

from optiumos import gitrepo, parse
from optiumos.gitrepo import Commit

SMALL_DIFF_LINES = 30


def signals(commit: Commit, status: str, changed_lines: int, cves: dict[str, str]) -> dict:
    return {
        "cc_stable": bool(parse.CC_STABLE.search(commit.message)),
        "cve": commit.sha in cves,
        "serious_bug": bool(parse.SERIOUS_BUG.search(commit.message)),
        "crash_report": bool(parse.CRASH_REPORT.search(commit.message)),
        "small_diff": changed_lines <= SMALL_DIFF_LINES,
        "clean": status == "clean",
    }


def breakdown(found: dict[str, bool], weights: dict[str, float]) -> dict[str, float]:
    return {name: weights[name] if present else 0 for name, present in found.items()}


def score(found: dict[str, bool], weights: dict[str, float]) -> float:
    return sum(breakdown(found, weights).values())


def load_cves(repo: Path, vulns_commit: str | None) -> dict[str, str]:
    """Map fix commit to CVE number, as published at one commit of the CVE repo.

    Reading an old commit gives exactly what was public then, so replays cannot see
    CVEs that were assigned later.
    """
    if not vulns_commit:
        return {}
    listing = gitrepo.run_git(
        "ls-tree", "-r", vulns_commit, "--", "cve/published/", repo=repo
    )
    names, blobs = [], []
    for line in listing.splitlines():
        details, path = line.split("\t")
        if path.endswith(".sha1"):
            names.append(Path(path).stem)
            blobs.append(details.split()[2])
    if not blobs:
        return {}
    contents = gitrepo.run_git("cat-file", "--batch", repo=repo, stdin="\n".join(blobs) + "\n")
    cves = {}
    remaining = iter(names)
    for line in contents.splitlines():
        if " blob " in line:  # header line that starts each file
            name = next(remaining)
        elif line.strip():
            cves[line.strip()] = name
    return cves


def vulns_at(repo: Path, ref: str, before: str) -> str | None:
    found = gitrepo.rev_list(repo, "-1", "--first-parent", f"--before={before}", ref)
    return found[0] if found else None

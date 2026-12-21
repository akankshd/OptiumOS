"""Thin wrapper around git commands."""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from optiumos.config import Remote


class GitError(Exception):
    """A git command failed. The message includes git's own error text."""


@dataclass(frozen=True)
class Commit:
    sha: str
    author: str
    date: str
    message: str

    @property
    def subject(self) -> str:
        return self.message.split("\n", 1)[0]


def run_git(
    *args: str,
    repo: Path | None = None,
    show_progress: bool = False,
    stdin: str | None = None,
    download: bool = False,
    ok_codes: tuple[int, ...] = (0,),
    env: dict[str, str] | None = None,
) -> str:
    """Run git and return its output. Never goes through a shell.

    download=True lets git fetch missing file contents from the server.
    """
    command = ["git"]
    if repo is not None:
        command += ["--git-dir", str(repo)]
    command += args
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=None if show_progress else subprocess.PIPE,
        encoding="utf-8",
        errors="replace",  # old kernel commits are not all valid UTF-8
        input=stdin,
        env={
            **os.environ,
            "GIT_TERMINAL_PROMPT": "0",  # fail instead of asking for a password
            "GIT_NO_LAZY_FETCH": "0" if download else "1",
            **(env or {}),
        },
    )
    if result.returncode not in ok_codes:
        detail = (result.stderr or "see output above").strip()
        raise GitError(f"git {args[0]} failed (exit {result.returncode}): {detail}")
    return result.stdout.strip("\n")


def remote_branch_sha(remote: Remote) -> str | None:
    """Return the branch's commit on the server, or None if it has no such branch.

    Raises GitError if the server cannot be reached.
    """
    output = run_git("ls-remote", "--heads", remote.url, f"refs/heads/{remote.branch}")
    return output.split()[0] if output else None


def create_bare_repo(repo: Path) -> None:
    """Create the shared bare repo. Safe to run again on an existing one."""
    repo.parent.mkdir(parents=True, exist_ok=True)
    run_git("init", "--quiet", "--bare", str(repo))


def fetch_branch(repo: Path, remote: Remote, skip_file_contents: bool = True) -> None:
    """Fetch one branch with its full history.

    skip_file_contents makes a "blobless" fetch: all commits and trees, with file
    contents downloaded later only when needed. This is not a shallow clone.
    """

    def configure(key: str, value: str) -> None:
        run_git("config", f"remote.{remote.name}.{key}", value, repo=repo)

    configure("url", remote.url)
    configure("fetch", f"+refs/heads/{remote.branch}:{remote.ref}")
    if skip_file_contents:
        configure("promisor", "true")
        configure("partialclonefilter", "blob:none")
    run_git("fetch", "--no-tags", "--progress", remote.name, repo=repo, show_progress=True)


def commit_info(repo: Path, ref: str) -> dict[str, str]:
    """Return the hash and commit date (ISO 8601) that a ref points to."""
    sha, date = run_git("log", "-1", "--format=%H %cI", ref, repo=repo).split()
    return {"sha": sha, "date": date}


def rev_list(repo: Path, *args: str) -> list[str]:
    return run_git("rev-list", *args, repo=repo).split()


def is_ancestor(repo: Path, older: str, newer: str) -> bool:
    try:
        run_git("merge-base", "--is-ancestor", older, newer, repo=repo)
    except GitError:
        return False
    return True


def read_commits(repo: Path, *args: str) -> list[Commit]:
    """Return non-merge commits, oldest first, for any git log arguments."""
    output = run_git(
        "log", "-z", "--no-merges", "--topo-order", "--reverse",
        "--format=%H%x1f%an%x1f%cI%x1f%B", *args, repo=repo,
    )  # fmt: skip
    return [
        Commit(*(part.strip() for part in record.split("\x1f", 3)))
        for record in output.split("\0")
        if record
    ]


def resolve_hashes(repo: Path, hashes: set[str]) -> dict[str, str]:
    """Expand abbreviated commit hashes. Unknown and ambiguous ones are left out."""
    ordered = sorted(hashes)
    output = run_git(
        "cat-file", "--batch-check=%(objectname) %(objecttype)",
        repo=repo, stdin="".join(f"{h}\n" for h in ordered),
    )  # fmt: skip
    resolved = {}
    for short, line in zip(ordered, output.splitlines(), strict=True):
        sha, kind = line.rsplit(" ", 1)
        if kind == "commit":
            resolved[short] = sha
    return resolved


def patch_ids(repo: Path, commits: list[str], paths: list[str]) -> dict[str, str]:
    """Map commit to patch-id, counting only changes under the given paths."""
    if not commits:
        return {}
    patches = run_git(
        "log", "--no-walk=unsorted", "--stdin", "-p", "--no-renames", "--no-ext-diff",
        "--format=commit %H", "--", *paths,
        repo=repo, stdin="\n".join(commits) + "\n", download=True,
    )  # fmt: skip
    output = run_git("patch-id", "--stable", stdin=patches + "\n")
    return {sha: patch for patch, sha in (line.split() for line in output.splitlines())}


def download_file_contents(
    repo: Path, remote: Remote, commits: list[str], paths: list[str]
) -> None:
    """Download, in bulk, the file versions these commits changed. Much faster than on demand."""
    if not commits:
        return
    output = run_git(
        "log", "--no-walk=unsorted", "--stdin", "--raw", "--no-abbrev", "--no-renames",
        "--format=", "--", *paths, repo=repo, stdin="\n".join(commits) + "\n",
    )  # fmt: skip
    blobs = {blob for line in output.splitlines() for blob in line.split()[2:4]} - {"0" * 40}
    if not blobs:
        return
    status = run_git("cat-file", "--batch-check", repo=repo, stdin="\n".join(sorted(blobs)) + "\n")
    missing = [line.split()[0] for line in status.splitlines() if line.endswith("missing")]
    for start in range(0, len(missing), 5000):
        run_git(
            "-c", "fetch.negotiationAlgorithm=noop", "fetch", remote.name, "--no-tags",
            "--no-write-fetch-head", "--filter=blob:none", "--stdin",
            repo=repo, stdin="\n".join(missing[start : start + 5000]) + "\n",
        )  # fmt: skip

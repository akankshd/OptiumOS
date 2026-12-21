"""Thin wrapper around git commands."""

import os
import subprocess
from pathlib import Path

from optiumos.config import Remote


class GitError(Exception):
    """A git command failed. The message includes git's own error text."""


def run_git(*args: str, repo: Path | None = None, show_progress: bool = False) -> str:
    """Run git and return its output. Never goes through a shell."""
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
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},  # fail instead of asking for a password
    )
    if result.returncode != 0:
        detail = (result.stderr or "see output above").strip()
        raise GitError(f"git {args[0]} failed (exit {result.returncode}): {detail}")
    return result.stdout.strip()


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

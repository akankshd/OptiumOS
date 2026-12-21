"""Builds tiny local git repos, so tests never touch the network."""

import subprocess
from pathlib import Path

import pytest

from optiumos.config import Config, Remote


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch):
    """Ignore the developer's own git settings."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.com")


def make_server(path: Path, branch: str, commits: int = 2) -> str:
    """Create a repo with some commits and return its URL."""

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True)

    path.mkdir()
    git("init", "--initial-branch", branch)
    git("config", "uploadpack.allowFilter", "true")
    for number in range(commits):
        (path / "file.txt").write_text(f"{path.name} version {number}\n")
        git("add", "file.txt")
        git("commit", "-m", f"commit {number}")
    return path.as_uri()


@pytest.fixture
def config(tmp_path) -> Config:
    """A config whose four remotes are small local repos."""
    branches = {
        "target": "chromeos-6.6",
        "source": "master",
        "stable": "linux-6.6.y",
        "vulns": "master",
    }
    remotes = {
        name: Remote(name, make_server(tmp_path / name, branch), branch)
        for name, branch in branches.items()
    }
    return Config(
        data_dir=tmp_path / "data", min_free_gb=1, subsystem=["net"], weights={}, **remotes
    )

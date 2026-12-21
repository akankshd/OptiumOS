"""A tiny pretend kernel, with mainline and target branches, for tests."""

import os
import subprocess
from datetime import datetime
from pathlib import Path


class Kernel:
    def __init__(self, path: Path):
        self.path = path
        path.mkdir()
        self.git("init", "--initial-branch", "master")
        self.git("config", "uploadpack.allowFilter", "true")
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")

    def git(self, *args: str, date: str = "2024-01-01") -> str:
        stamp = datetime.fromisoformat(date).strftime("%Y-%m-%dT12:00:00+0000")
        env = {"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}
        return subprocess.run(
            ["git", "-C", str(self.path), *args],
            check=True, capture_output=True, text=True, env={**os.environ, **env},
        ).stdout.strip()  # fmt: skip

    def commit(self, message: str, files: dict[str, str], date: str = "2024-01-01") -> str:
        for name, text in files.items():
            path = self.path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            self.git("add", name)
        self.git("commit", "--allow-empty", "-m", message, date=date)
        return self.git("rev-parse", "HEAD")

    def switch(self, branch: str, create: bool = False) -> None:
        self.git("switch", *(["-c"] if create else []), branch)

    def merge(self, branch: str, date: str) -> str:
        self.git("merge", "--no-ff", "-m", f"Merge {branch}", branch, date=date)
        return self.git("rev-parse", "HEAD")

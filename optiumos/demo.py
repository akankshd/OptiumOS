"""Runs the finder on a tiny made-up kernel, so anyone can try it without the real one."""

import os
import subprocess
import tempfile
from pathlib import Path

from optiumos import analyze, fetch
from optiumos.config import Config, Remote
from optiumos.history import History

AUTHOR = {
    "GIT_AUTHOR_NAME": "Sample Author",
    "GIT_AUTHOR_EMAIL": "sample@example.com",
    "GIT_COMMITTER_NAME": "Sample Author",
    "GIT_COMMITTER_EMAIL": "sample@example.com",
}
START = [f"line {n}" for n in range(30)]


def build_sample(path: Path) -> None:
    """Create mainline and target branches: one fix is copied, one conflicts, two are missing."""
    path.mkdir()

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=path, env={**os.environ, **AUTHOR},
            check=True, capture_output=True, text=True,
        ).stdout.strip()  # fmt: skip

    def commit(message: str, changes: dict[str, str]) -> str:
        """Set line 5 of each file to the given text."""
        for name, line in changes.items():
            (path / "net" / name).write_text("\n".join([*START[:5], line, *START[6:]]) + "\n")
        git("add", ".")
        git("commit", "-m", message)
        return git("rev-parse", "HEAD")

    git("init", "--initial-branch", "mainline")
    git("config", "uploadpack.allowFilter", "true")
    git("config", "uploadpack.allowAnySHA1InWant", "true")
    (path / "net").mkdir()
    names = ("radio.c", "socket.c", "pairing.c", "timer.c")
    bug = commit("net: add sample drivers", {name: "buggy line" for name in names})[:12]
    git("branch", "older-kernel")

    tags = f'Fixes: {bug} ("net: add sample drivers")'
    commit(f"net: fix typo in radio\n\n{tags}", {"radio.c": "tidy line"})
    commit(
        f"net: fix use-after-free in socket\n\n{tags}\nCc: stable@vger.kernel.org",
        {"socket.c": "safe line"},
    )
    commit(f"net: fix deadlock in pairing\n\n{tags}", {"pairing.c": "unlocked line"})
    copied = commit(f"net: fix timer\n\n{tags}", {"timer.c": "fixed line"})

    git("switch", "older-kernel")
    commit("CHROMIUM: net: local pairing change", {"pairing.c": "local line"})
    commit(
        f"UPSTREAM: net: fix timer\n\n(cherry picked from commit {copied})",
        {"timer.c": "fixed line"},
    )


def run(weights: dict[str, float]) -> None:
    with tempfile.TemporaryDirectory() as folder:
        kernel = Path(folder) / "sample-kernel"
        build_sample(kernel)
        url = kernel.as_uri()
        config = Config(
            data_dir=Path(folder) / "data",
            min_free_gb=0,
            subsystem=["net"],
            target=Remote("target", url, "older-kernel"),
            source=Remote("source", url, "mainline"),
            stable=Remote("stable", url, "older-kernel"),
            vulns=Remote("vulns", url, "mainline"),
            weights=weights,
        )
        fetch.fetch_all(config)
        history = History(config)
        view = history.target_view(history.target_tip)
        fixes, decisions = analyze.analyze(history, view, history.source_tip, {}, weights)

        print("\nSAMPLE DATA: a made-up kernel, not real results\n")
        for rank, fix in enumerate(fixes, start=1):
            print(f"{rank}. score {fix.score}  {fix.result.status:<8}  {fix.commit.subject}")
            for name, hunk in fix.result.hunks.items():
                print(f"\n   Conflict in {name}:")
                print("   " + hunk.replace("\n", "\n   ") + "\n")
        for decision in decisions:
            if not decision.kept:
                print(f"Skipped: {decision.commit.subject} ({decision.reason})")

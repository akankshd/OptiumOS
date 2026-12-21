"""Checks that this machine has what OptiumOS needs."""

import json
import platform
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from optiumos import gitrepo
from optiumos.config import Config, Remote


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str
    required: bool = True

    @property
    def label(self) -> str:
        if self.ok:
            return "OK"
        return "FAIL" if self.required else "WARN"


def parse_version(text: str) -> tuple[int, ...] | None:
    """Find the first dotted number: 'git version 2.50.1 (Apple)' -> (2, 50, 1)."""
    match = re.search(r"\d+(?:\.\d+)+", text)
    return tuple(int(part) for part in match.group().split(".")) if match else None


def check_tool(
    name: str, minimum: tuple[int, ...] | None = None, needed_for: str | None = None
) -> Check:
    """Check a tool is installed and new enough.

    needed_for names a later milestone, which makes a problem a warning, not a failure.
    """
    required = needed_for is None
    suffix = f" (needed for {needed_for})" if needed_for else ""
    if shutil.which(name) is None:
        return Check(name, False, f"not found{suffix}", required)
    if minimum is None:
        return Check(name, True, "found", required)

    result = subprocess.run([name, "--version"], capture_output=True, text=True)
    version = parse_version(result.stdout)
    wanted = ".".join(map(str, minimum))
    if version is None:
        return Check(name, False, f"could not read version, need {wanted}+{suffix}", required)
    found = ".".join(map(str, version))
    if version < minimum:
        return Check(name, False, f"{found}, need {wanted}+{suffix}", required)
    return Check(name, True, found, required)


def check_branch(remote: Remote) -> Check:
    name = f"{remote.name} branch"
    try:
        sha = gitrepo.remote_branch_sha(remote)
    except gitrepo.GitError as error:
        return Check(name, False, f"{remote.branch}: {error}")
    if sha is None:
        return Check(name, False, f"{remote.branch} does not exist at {remote.url}")
    return Check(name, True, f"{remote.branch} at {sha[:12]}")


def check_disk(minimum_gb: int) -> Check:
    free_gb = shutil.disk_usage(Path.cwd()).free // 10**9
    detail = f"{free_gb} GB free, {minimum_gb} GB recommended"
    return Check("disk", free_gb >= minimum_gb, detail, required=False)


def check_data(config: Config) -> Check:
    try:
        record = json.loads(config.fetch_record_path.read_text())
    except FileNotFoundError:
        return Check("kernel data", False, "not fetched, run: optiumos fetch", required=False)
    target = record["branches"]["target"]
    detail = f"fetched {record['fetched_at']}, {target['branch']} last commit {target['date']}"
    if record["used_fallback"]:
        detail += " (FALLBACK: stable branch, not ChromeOS)"
    return Check("kernel data", True, detail, required=False)


def run_checks(config: Config) -> list[Check]:
    checks = [
        Check("python", True, platform.python_version()),  # pip enforces the minimum
        check_tool("git", (2, 40)),
        check_tool("node", (20, 0), needed_for="M4"),
    ]
    checks += [
        check_tool(tool, needed_for="M6")
        for tool in ("cc", "make", "flex", "bison", "bc", "qemu-system-x86_64")
    ]
    checks.append(check_disk(config.min_free_gb))
    checks += [
        check_branch(remote)
        for remote in (config.target, config.source, config.stable, config.vulns)
    ]
    checks.append(check_data(config))
    return checks

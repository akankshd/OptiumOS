"""Downloads the kernel data and records exactly what was downloaded."""

import json
from dataclasses import replace
from datetime import UTC, datetime

from optiumos import gitrepo
from optiumos.config import Config, Remote


def choose_target(config: Config) -> tuple[Remote, str | None]:
    """Return the target to use, and the reason if we fell back to stable.

    We fall back only when the server cannot be reached. A missing branch is a
    config mistake, so it is reported instead of being hidden.
    """
    try:
        sha = gitrepo.remote_branch_sha(config.target)
    except gitrepo.GitError as error:
        fallback = replace(config.stable, name="target")
        return fallback, f"Target server unreachable, using {fallback.branch}: {error}"
    if sha is None:
        raise gitrepo.GitError(
            f"branch {config.target.branch} does not exist at {config.target.url}"
        )
    return config.target, None


def fetch_all(config: Config) -> dict:
    """Fetch every remote into one bare repo and write data/fetch.json."""
    started = datetime.now(UTC)
    target, fallback_reason = choose_target(config)

    repo = config.repo_path
    gitrepo.create_bare_repo(repo)
    branches = {}
    # Mainline goes first because the other kernel branches share most of its history.
    for remote in (config.source, config.stable, target, config.vulns):
        print(f"Fetching {remote.name}: {remote.branch} from {remote.url}", flush=True)
        # The CVE repo is small and we read all its files, so download them now.
        gitrepo.fetch_branch(repo, remote, skip_file_contents=remote.name != "vulns")
        branches[remote.name] = {
            "url": remote.url,
            "branch": remote.branch,
            "ref": remote.ref,
            **gitrepo.commit_info(repo, remote.ref),
        }

    print("Writing commit-graph (makes history searches faster)", flush=True)
    gitrepo.run_git("commit-graph", "write", "--reachable", repo=repo, show_progress=True)

    record = {
        "fetched_at": started.isoformat(timespec="seconds"),
        "used_fallback": fallback_reason is not None,
        "fallback_reason": fallback_reason,
        "branches": branches,
    }
    config.fetch_record_path.write_text(json.dumps(record, indent=2) + "\n")
    return record

"""Loads kernel history once, then answers questions about it as of any date."""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from optiumos import gitrepo, parse
from optiumos.config import Config
from optiumos.gitrepo import Commit


@dataclass
class TargetView:
    """What the target branch contains at one commit, beyond the history shared with mainline."""

    sha: str
    commits: list[Commit]
    patch_ids: dict[str, str]
    references: dict[str, str] = field(default_factory=dict)
    subjects: dict[tuple[str, str], str] = field(default_factory=dict)
    patches: dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        for commit in self.commits:
            for reference in parse.upstream_references(commit.message):
                self.references[reference] = commit.sha
            self.subjects[identity(commit)] = commit.sha
            if commit.sha in self.patch_ids:
                self.patches[self.patch_ids[commit.sha]] = commit.sha
        self.short_references = {r: sha for r, sha in self.references.items() if len(r) < 40}

    def find_copy(self, commit: Commit, patch_id: str | None) -> tuple[str, str] | None:
        """Return (target commit, how it matched) if the target already has this commit."""
        if commit.sha in self.references:
            return self.references[commit.sha], "message reference"
        for short, sha in self.short_references.items():
            if commit.sha.startswith(short):
                return sha, "message reference"
        if patch_id in self.patches:
            return self.patches[patch_id], "same patch-id"
        if identity(commit) in self.subjects:
            return self.subjects[identity(commit)], "same author and subject"
        return None


def identity(commit: Commit) -> tuple[str, str]:
    return commit.author.lower(), parse.plain_subject(commit.subject)


class History:
    def __init__(self, config: Config):
        self.repo: Path = config.repo_path
        self.paths = config.subsystem
        self.target_tip = gitrepo.commit_info(self.repo, config.target.ref)["sha"]
        self.source_tip = gitrepo.commit_info(self.repo, config.source.ref)["sha"]
        self.base = gitrepo.run_git("merge-base", self.target_tip, self.source_tip, repo=self.repo)

        # The target is loaded for all paths, because a bug can start outside the subsystem.
        self.target_commits = gitrepo.read_commits(self.repo, f"{self.base}..{self.target_tip}")
        self.source_commits = gitrepo.read_commits(
            self.repo, "--full-history", f"{self.base}..{self.source_tip}", "--", *self.paths
        )
        in_subsystem = gitrepo.rev_list(
            self.repo, "--no-merges", "--full-history",
            f"{self.base}..{self.target_tip}", "--", *self.paths,
        )  # fmt: skip
        self.target_in_subsystem = set(in_subsystem)

        source_shas = [c.sha for c in self.source_commits]
        gitrepo.download_file_contents(self.repo, config.source, source_shas, self.paths)
        gitrepo.download_file_contents(self.repo, config.target, in_subsystem, self.paths)
        self.source_patch_ids = gitrepo.patch_ids(self.repo, source_shas, self.paths)
        self.target_patch_ids = gitrepo.patch_ids(self.repo, in_subsystem, self.paths)

        hashes = {h for c in self.source_commits for h in parse.fixes(c.message)}
        self.resolved = gitrepo.resolve_hashes(self.repo, hashes)
        self._commits = {c.sha: c for c in self.source_commits}
        self._timelines = {
            tip: self._timeline(tip) for tip in {self.target_tip, self.source_tip}
        }

    def commit(self, sha: str) -> Commit:
        if sha not in self._commits:
            self._commits[sha] = gitrepo.read_commits(self.repo, "--no-walk", sha)[0]
        return self._commits[sha]

    def _timeline(self, tip: str) -> list[tuple[int, str]]:
        """First-parent commits, oldest first, with the time each one had landed by.

        Commit dates can be out of order. Using the latest date seen so far means a
        commit is never treated as landing earlier than one it was built on.
        """
        lines = gitrepo.run_git(
            "log", "--first-parent", "--reverse", "--format=%ct %H",
            f"{self.base}..{tip}", repo=self.repo,
        )  # fmt: skip
        timeline, latest = [], 0
        for line in lines.splitlines():
            seconds, sha = line.split()
            latest = max(latest, int(seconds))
            timeline.append((latest, sha))
        return timeline

    def _state_at(self, tip: str, when: datetime) -> str:
        state = self.base
        for landed, sha in self._timelines[tip]:
            if landed > when.timestamp():
                break
            state = sha
        return state

    def target_at(self, when: datetime) -> str:
        return self._state_at(self.target_tip, when)

    def source_at(self, when: datetime) -> str:
        return self._state_at(self.source_tip, when)

    def target_view(self, target_sha: str) -> TargetView:
        present = set(gitrepo.rev_list(self.repo, f"{self.base}..{target_sha}"))
        commits = [c for c in self.target_commits if c.sha in present]
        return TargetView(target_sha, commits, self.target_patch_ids)

    def source_commits_at(self, source_sha: str, after: str | None = None) -> list[Commit]:
        """Subsystem commits in mainline at source_sha, leaving out those already in `after`."""
        present = set(gitrepo.rev_list(self.repo, f"{after or self.base}..{source_sha}"))
        return [c for c in self.source_commits if c.sha in present]

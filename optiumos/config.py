"""Loads the TOML config file."""

import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Remote:
    name: str
    url: str
    branch: str

    @property
    def ref(self) -> str:
        """Where this branch is stored in our local bare repo."""
        return f"refs/remotes/{self.name}/{self.branch}"


@dataclass(frozen=True)
class Config:
    data_dir: Path
    min_free_gb: int
    subsystem: list[str]
    target: Remote
    source: Remote
    stable: Remote
    vulns: Remote

    @property
    def repo_path(self) -> Path:
        return self.data_dir / "kernel.git"

    @property
    def fetch_record_path(self) -> Path:
        return self.data_dir / "fetch.json"


def load(path: Path) -> Config:
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    remotes = {
        name: Remote(name, raw[name]["url"], raw[name]["branch"])
        for name in ("target", "source", "stable", "vulns")
    }
    return Config(
        data_dir=Path(raw["data"]["dir"]),
        min_free_gb=raw["data"]["min_free_gb"],
        subsystem=raw["subsystem"],
        **remotes,
    )

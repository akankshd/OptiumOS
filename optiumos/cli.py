"""Command line entry point."""

import argparse
import sys
from pathlib import Path

from optiumos import config as config_file
from optiumos import doctor, fetch
from optiumos.gitrepo import GitError


def run_doctor(config: config_file.Config) -> int:
    checks = doctor.run_checks(config)
    for check in checks:
        print(f"{check.label:<5} {check.name:<20} {check.detail}")
    failed = any(check.label == "FAIL" for check in checks)
    return 1 if failed else 0


def run_fetch(config: config_file.Config) -> int:
    record = fetch.fetch_all(config)
    if record["used_fallback"]:
        print(f"WARNING: {record['fallback_reason']}", file=sys.stderr)
    for name, branch in record["branches"].items():
        print(f"{name:<8} {branch['branch']:<14} {branch['sha'][:12]}  {branch['date']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="optiumos", description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/default.toml"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="check tool versions and branches")
    commands.add_parser("fetch", help="download the kernel data")
    args = parser.parse_args(argv)

    handlers = {"doctor": run_doctor, "fetch": run_fetch}
    try:
        return handlers[args.command](config_file.load(args.config))
    except (GitError, FileNotFoundError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

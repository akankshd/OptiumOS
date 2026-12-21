"""Command line entry point."""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from optiumos import (
    analyze,
    demo,
    doctor,
    explain_run,
    explainer,
    export,
    fetch,
    ranker,
    replay,
    summarize,
)
from optiumos import config as config_file
from optiumos.config import Config
from optiumos.gitrepo import GitError, run_git
from optiumos.history import History


def run_doctor(config: Config, args: argparse.Namespace) -> int:
    checks = doctor.run_checks(config)
    for check in checks:
        print(f"{check.label:<5} {check.name:<20} {check.detail}")
    failed = any(check.label == "FAIL" for check in checks)
    return 1 if failed else 0


def run_fetch(config: Config, args: argparse.Namespace) -> int:
    record = fetch.fetch_all(config)
    if record["used_fallback"]:
        print(f"WARNING: {record['fallback_reason']}", file=sys.stderr)
    for name, branch in record["branches"].items():
        print(f"{name:<8} {branch['branch']:<14} {branch['sha'][:12]}  {branch['date']}")
    return 0


def source_info(config: Config) -> dict:
    """Describes the data behind a result, including whether the fallback was used."""
    record = json.loads(config.fetch_record_path.read_text())
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "data_fetched_at": record["fetched_at"],
        "used_fallback": record["used_fallback"],
        "target": record["branches"]["target"],
        "source": record["branches"]["source"],
        "subsystem": config.subsystem,
        "weights": config.weights,
    }


def analyze_now(config: Config, history: History):
    cves = ranker.load_cves(history.repo, config.vulns.ref)
    view = history.target_view(history.target_tip)
    return analyze.analyze(history, view, history.source_tip, cves, config.weights)


def run_find(config: Config, args: argparse.Namespace) -> int:
    fixes, decisions = analyze_now(config, History(config))
    records = [
        export.fix_record(fix, rank, config.subsystem, config.weights)
        for rank, fix in enumerate(fixes, start=1)
    ]
    dropped = [
        {"sha": d.commit.sha, "subject": d.commit.subject, "reason": d.reason}
        for d in decisions
        if not d.kept
    ]
    statuses = [fix.result.status for fix in fixes]
    counts = {
        "missing": len(fixes),
        **{status: statuses.count(status) for status in ("clean", "conflict", "error")},
        "dropped": len(dropped),
    }
    path = export.write_json(
        "current.json",
        {**source_info(config), "counts": counts, "fixes": records, "dropped": dropped},
    )
    for record in records[: args.limit]:
        print(
            f"{record['rank']:>4} {record['score']:>5} {record['status']:<9}"
            f" {record['sha'][:12]} {record['subject']}"
        )
    print(f"{counts}\nSaved to {path}")
    return 0


def run_test(config: Config, args: argparse.Namespace) -> int:
    """Print the cherry-pick result for one fix, or for all of them."""
    saved = export.read_json("current.json")
    if saved is None:
        print("Run `optiumos find` first", file=sys.stderr)
        return 1
    for record in saved["fixes"]:
        if args.commit and not record["sha"].startswith(args.commit):
            continue
        print(f"{record['status']:<9} {record['sha'][:12]} {record['subject']}")
        if args.commit:
            for name, hunk in record["hunks"].items():
                print(f"\n{name}\n{hunk}")
            for sha in record["prerequisites"]:
                print(f"possible prerequisite: {sha}")
    return 0


def replay_dates(first: datetime, last: datetime, config: Config) -> list[datetime]:
    fetched = json.loads(config.fetch_record_path.read_text())["fetched_at"]
    dates = replay.month_starts(first, last)
    too_late = [
        d for d in dates
        if (datetime.fromisoformat(fetched) - d).days < config.answer_days
    ]  # fmt: skip
    for when in too_late:
        print(f"Skipping {when.date()}: its answers are not complete yet", file=sys.stderr)
    return [d for d in dates if d not in too_late]


def run_replay(config: Config, args: argparse.Namespace) -> int:
    history = History(config)
    records = []
    for when in replay_dates(args.first, args.last, config):
        record, _, _ = replay.replay_date(config, history, when)
        print(f"{record['date']}: listed {record['listed']}, backported {record['backported']}")
        records.append(record)
    summary = replay.summarize(records)
    path = export.write_json(
        "replay.json", {**source_info(config), "summary": summary, "dates": records}
    )
    print(json.dumps(summary, indent=2))
    print(f"Saved to {path}")
    return 0


def run_tune(config: Config, args: argparse.Namespace) -> int:
    saved = export.read_json("replay.json")
    if saved is None:
        print("Run `optiumos replay` first", file=sys.stderr)
        return 1
    default = saved["weights"]
    train, test = replay.split_dates(saved["dates"], config.answer_days)
    tuned = replay.tune(train, default)
    result = {
        "default_weights": default,
        "tuned_weights": tuned,
        "tuning_dates": {
            "default": replay.summarize(replay.rescore(train, default)),
            "tuned": replay.summarize(replay.rescore(train, tuned)),
        },
        "later_dates": {
            "default": replay.summarize(replay.rescore(test, default)),
            "tuned": replay.summarize(replay.rescore(test, tuned)),
        },
    }
    path = export.write_json("tuning.json", result)
    print(f"Tuned weights: {tuned}")
    for name in ("default", "tuned"):
        print(name, json.dumps(result["later_dates"][name].get("scores", {}).get("optiumos")))
    print(f"Saved to {path}")
    return 0


def run_conflicts(config: Config, args: argparse.Namespace) -> int:
    history = History(config)
    current, _ = analyze_now(config, history)
    dates = replay_dates(args.first, args.last, config)
    conflicts = explain_run.collect(config, history, current, dates)
    path = config.data_dir / "conflicts.json"
    path.write_text(json.dumps({**source_info(config), "conflicts": conflicts}) + "\n")
    print(f"Collected {len(conflicts)} conflicts in {path}")
    return 0


def run_explain(config: Config, args: argparse.Namespace) -> int:
    api_key = explainer.load_api_key(config.llm["api_key_variable"])
    if not api_key:
        print(f"Set {config.llm['api_key_variable']} to use the explainer", file=sys.stderr)
        return 1
    collected = json.loads((config.data_dir / "conflicts.json").read_text())
    engine = explainer.Explainer(config, explainer.Gemini(config.llm, api_key))
    records = explain_run.explain(engine, collected.pop("conflicts"))

    cutoff = config.llm["training_cutoff"]
    result = {
        **collected,
        "label": explainer.LABEL,
        "model": engine.provider.name,
        "training_cutoff": cutoff,
        "calls_this_run": engine.calls,
        "dollars_this_run": round(engine.dollars, 4),
        "groups": explain_run.summarize(records, cutoff),
        "explanations": records,
    }
    path = export.write_json("explanations.json", result)
    print(json.dumps(result["groups"], indent=2))
    print(f"{engine.calls} calls, ${engine.dollars:.2f}. Saved to {path}")
    return 0


def run_summarize(config: Config, args: argparse.Namespace) -> int:
    api_key = explainer.load_api_key(config.llm["api_key_variable"])
    saved = export.read_json("current.json")
    if not api_key or saved is None:
        print("Needs an API key and the output of `optiumos find`", file=sys.stderr)
        return 1
    model = config.llm["summary_model"]
    provider = explainer.Gemini({**config.llm, "model": model}, api_key)
    previous = export.read_json("summaries.json") or {"summaries": {}}
    done = summarize.summarize(provider, saved["fixes"], previous["summaries"])
    path = export.write_json(
        "summaries.json", {"label": explainer.LABEL, "model": model, "summaries": done}
    )
    print(f"{len(done)} of {len(saved['fixes'])} fixes summarized. Saved to {path}")
    return 0


def run_export_patches(config: Config, args: argparse.Namespace) -> int:
    """Save clean fixes as patches for the build check, which runs on Linux."""
    history = History(config)
    fixes, _ = analyze_now(config, history)
    folder = export.RESULTS / "patches"
    folder.mkdir(parents=True, exist_ok=True)
    clean = [f for f in fixes if f.result.status == "clean"][: args.limit]
    for fix in clean:
        patch = run_git(
            "diff", "--no-renames", history.target_tip, fix.result.tree,
            repo=history.repo, download=True,
        )  # fmt: skip
        (folder / f"{fix.commit.sha}.patch").write_text(patch + "\n")
    manifest = {
        "target_url": config.target.url,
        "target_sha": history.target_tip,
        "patches": [
            {"sha": f.commit.sha, "subject": f.commit.subject, "files": f.files} for f in clean
        ],
    }
    print(f"Saved {len(clean)} patches, {export.write_json('patches/manifest.json', manifest)}")
    return 0


def run_demo(config: Config, args: argparse.Namespace) -> int:
    demo.run(config.weights)
    return 0


def date_argument(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def add_date_arguments(command: argparse.ArgumentParser) -> None:
    command.add_argument("--from", dest="first", type=date_argument, required=True)
    command.add_argument("--to", dest="last", type=date_argument, required=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="optiumos", description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/default.toml"))
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, handler, help_text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=help_text)
        command.set_defaults(handler=handler)
        return command

    add("demo", run_demo, "try the tool on a tiny made-up kernel")
    add("doctor", run_doctor, "check tool versions and branches")
    add("fetch", run_fetch, "download the kernel data")
    find = add("find", run_find, "find, test and rank missing fixes")
    find.add_argument("--limit", type=int, default=25, help="how many to print")
    test = add("test", run_test, "show cherry-pick results")
    test.add_argument("commit", nargs="?", help="show conflict details for one fix")
    add_date_arguments(add("replay", run_replay, "score the tool against past backports"))
    add("tune", run_tune, "tune weights on earlier replay dates")
    add_date_arguments(add("conflicts", run_conflicts, "collect conflicts for the explainer"))
    add("explain", run_explain, "explain the collected conflicts with an LLM")
    add("summarize", run_summarize, "write short plain-English summaries with an LLM")
    patches = add("export-patches", run_export_patches, "save clean fixes for the build check")
    patches.add_argument("--limit", type=int, default=15)

    args = parser.parse_args(argv)
    try:
        return args.handler(config_file.load(args.config), args)
    except (GitError, FileNotFoundError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

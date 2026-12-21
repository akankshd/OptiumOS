"""Rewinds the kernel to past dates and checks the ranking against what engineers did next."""

import difflib
import itertools
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from optiumos import gitrepo, parse, ranker
from optiumos.analyze import RankedFix, analyze
from optiumos.config import Config
from optiumos.history import History, TargetView

CUTOFFS = (10, 25, 50)


@dataclass(frozen=True)
class Backport:
    upstream: str
    target_commit: str
    route: str  # individual_pick or stable_merge


def month_starts(first: datetime, last: datetime) -> list[datetime]:
    months = []
    year, month = first.year, first.month
    while (when := datetime(year, month, 1, tzinfo=UTC)) <= last:
        if when >= first:
            months.append(when)
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def find_backports(
    history: History, view: TargetView, source_sha: str, later_target: str
) -> dict[str, Backport]:
    """Subsystem commits in mainline at T that landed in the target after T."""
    upstream = history.source_commits_at(source_sha)
    landed = set(gitrepo.rev_list(history.repo, f"{view.sha}..{later_target}"))
    picks = set(gitrepo.rev_list(history.repo, "--first-parent", f"{view.sha}..{later_target}"))
    new_commits = [
        c for c in history.target_commits if c.sha in landed and c.sha in history.target_in_subsystem
    ]
    new = TargetView(later_target, new_commits, history.target_patch_ids)

    backports = {}
    for commit in upstream:
        patch_id = history.source_patch_ids.get(commit.sha)
        copy = new.find_copy(commit, patch_id)
        if copy and not view.find_copy(commit, patch_id):
            route = "individual_pick" if copy[0] in picks else "stable_merge"
            backports[commit.sha] = Backport(commit.sha, copy[0], route)
    return backports


def rankings(fixes: list[RankedFix]) -> dict[str, list[RankedFix]]:
    return {
        "optiumos": fixes,
        "cc_stable_first": sorted(fixes, key=lambda f: (-f.signals["cc_stable"], -f.order)),
        "newest_first": sorted(fixes, key=lambda f: -f.order),
    }


def count_hits(order: list[RankedFix], answers: set[str]) -> dict[str, float]:
    return {str(k): sum(f.commit.sha in answers for f in order[:k]) for k in CUTOFFS}


def random_hits(size: int, relevant: int) -> dict[str, float]:
    """Expected hits for a random order, worked out exactly instead of by sampling."""
    return {str(k): relevant * min(k, size) / size if size else 0 for k in CUTOFFS}


def recall_counts(
    history: History, backports: dict[str, Backport], listed: set[str], window: set[str]
) -> dict[str, dict[str, int]]:
    """How many real backports the finder listed, for four definitions of "all backports"."""

    def has_tag(sha: str) -> bool:
        return parse.has_fixes_line(history.commit(sha).message)

    groups = {
        "all_ages_any_commit": set(backports),
        "all_ages_with_fixes_tag": {s for s in backports if has_tag(s)},
        "last_90_days_any_commit": set(backports) & window,
        "last_90_days_with_fixes_tag": {s for s in backports if s in window and has_tag(s)},
    }
    return {name: {"listed": len(g & listed), "total": len(g)} for name, g in groups.items()}


def matches_engineer(history: History, fix: RankedFix, target: str, backport: Backport) -> bool:
    """Did our automatic merge make the same change the engineer committed?"""

    def patch_id(old: str, new: str) -> str:
        diff = gitrepo.run_git(
            "diff", "--no-renames", "--no-ext-diff", old, new, repo=history.repo, download=True
        )
        return gitrepo.run_git("patch-id", "--stable", stdin=diff + "\n").split(" ")[0]

    ours = patch_id(target, fix.result.tree)
    theirs = patch_id(f"{backport.target_commit}^", backport.target_commit)
    return ours == theirs


def replay_date(
    config: Config, history: History, when: datetime
) -> tuple[dict, list[RankedFix], dict[str, Backport]]:
    target_sha = history.target_at(when)
    source_sha = history.source_at(when)
    window_start = history.source_at(when - timedelta(days=config.lookback_days))
    view = history.target_view(target_sha)
    vulns = ranker.vulns_at(history.repo, config.vulns.ref, when.isoformat())
    cves = ranker.load_cves(history.repo, vulns)

    fixes, _ = analyze(history, view, source_sha, cves, config.weights, after=window_start)

    # Everything above uses only information from before T. The answers start here.
    later = history.target_at(when + timedelta(days=config.answer_days))
    backports = find_backports(history, view, source_sha, later)
    listed = {f.commit.sha for f in fixes}
    answers = listed & set(backports)
    window = {c.sha for c in history.source_commits_at(source_sha, window_start)}

    hits = {name: count_hits(order, answers) for name, order in rankings(fixes).items()}
    hits["random"] = random_hits(len(fixes), len(answers))
    clean = [f for f in fixes if f.commit.sha in answers and f.result.status == "clean"]
    record = {
        "date": when.date().isoformat(),
        "target_sha": target_sha,
        "source_sha": source_sha,
        "listed": len(fixes),
        "backported": len(answers),
        "routes": {
            route: sum(backports[sha].route == route for sha in answers)
            for route in ("individual_pick", "stable_merge")
        },
        "hits": hits,
        "finder_recall": recall_counts(history, backports, listed, window),
        "clean_prediction": {
            "checked": len(clean),
            "matched": sum(
                matches_engineer(history, f, target_sha, backports[f.commit.sha]) for f in clean
            ),
        },
        "fixes": [
            {
                "sha": f.commit.sha,
                "subject": f.commit.subject,
                "order": f.order,
                "status": f.result.status,
                "signals": f.signals,
                "backported": f.commit.sha in answers,
                "route": backports[f.commit.sha].route if f.commit.sha in answers else None,
            }
            for f in fixes
        ],
    }
    return record, fixes, backports


def summarize(dates: list[dict]) -> dict:
    """Combine dates by adding up counts, so dates with more fixes count for more."""
    methods = ("optiumos", "cc_stable_first", "newest_first", "random")

    def ratio(top: float, bottom: float) -> float | None:
        return round(top / bottom, 4) if bottom else None

    scores = {}
    for method in methods:
        scores[method] = {
            f"precision_at_{k}": ratio(
                sum(d["hits"][method][str(k)] for d in dates),
                sum(min(k, d["listed"]) for d in dates),
            )
            for k in CUTOFFS
        }
        scores[method]["recall_at_50"] = ratio(
            sum(d["hits"][method]["50"] for d in dates), sum(d["backported"] for d in dates)
        )

    def add_up(key: str) -> dict:
        return {
            name: sum(d[key][name] for d in dates) for name in (dates[0][key] if dates else {})
        }

    recall = {}
    for name in dates[0]["finder_recall"] if dates else {}:
        listed = sum(d["finder_recall"][name]["listed"] for d in dates)
        total = sum(d["finder_recall"][name]["total"] for d in dates)
        recall[name] = {"listed": listed, "total": total, "recall": ratio(listed, total)}

    clean = add_up("clean_prediction")
    return {
        "dates": [d["date"] for d in dates],
        "listed": sum(d["listed"] for d in dates),
        "backported": sum(d["backported"] for d in dates),
        "unique_backported": len(
            {f["sha"] for d in dates for f in d["fixes"] if f["backported"]}
        ),
        "routes": add_up("routes"),
        "scores": scores,
        "finder_recall": recall,
        "clean_prediction": {
            **clean, "rate": ratio(clean.get("matched", 0), clean.get("checked", 0)),
        },
    }  # fmt: skip


def rescore(dates: list[dict], weights: dict[str, float]) -> list[dict]:
    """Re-rank saved replay results with new weights. No git needed."""
    rescored = []
    for date in dates:
        fixes = rank_saved(date["fixes"], weights)
        hits = {str(k): sum(f["backported"] for f in fixes[:k]) for k in CUTOFFS}
        rescored.append({**date, "fixes": fixes, "hits": {**date["hits"], "optiumos": hits}})
    return rescored


def rank_saved(fixes: list[dict], weights: dict[str, float]) -> list[dict]:
    return sorted(fixes, key=lambda f: (-ranker.score(f["signals"], weights), -f["order"]))


def average_precision(fixes: list[dict]) -> float:
    """Rewards putting real backports near the top. 1.0 is a perfect order."""
    hits, total = 0, 0.0
    for position, fix in enumerate(fixes, start=1):
        if fix["backported"]:
            hits += 1
            total += hits / position
    return total / hits if hits else 0.0


def split_dates(dates: list[dict], answer_days: int) -> tuple[list[dict], list[dict]]:
    """Earlier half for tuning. Later dates start after the last tuning answer is known."""
    train = dates[: len(dates) // 2]
    if not train:
        return [], []
    last_answer = datetime.fromisoformat(train[-1]["date"]) + timedelta(days=answer_days)
    test = [d for d in dates if datetime.fromisoformat(d["date"]) >= last_answer]
    return train, test


def tune(train: list[dict], default: dict[str, float]) -> dict[str, float]:
    """Try every combination of weights from 0 to 3 and keep the best on the tuning dates."""

    def quality(weights: dict[str, float]) -> tuple[float, float]:
        scores = [average_precision(rank_saved(d["fixes"], weights)) for d in train]
        distance = sum(abs(weights[name] - default[name]) for name in default)
        return sum(scores), -distance  # on a tie, stay close to the defaults

    options = (
        dict(zip(default, values, strict=True))
        for values in itertools.product(range(4), repeat=len(default))
    )
    return max(options, key=quality)


def similarity(ours: str, theirs: str) -> float:
    """How alike two diffs are, comparing only added and removed lines. 1.0 is identical."""
    def changes(diff: str) -> list[str]:
        return [
            line[0] + line[1:].strip()
            for line in diff.splitlines()
            if line[:1] in "+-" and not line.startswith(("+++", "---")) and line[1:].strip()
        ]

    return round(difflib.SequenceMatcher(None, changes(ours), changes(theirs)).ratio(), 4)


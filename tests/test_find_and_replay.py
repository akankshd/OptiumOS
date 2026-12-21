import json
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from kernel import Kernel

from optiumos import fetch, finder, replay, tester
from optiumos.config import Config, Remote
from optiumos.history import History

WEIGHTS = {
    "cc_stable": 3, "cve": 4, "serious_bug": 2, "crash_report": 2, "small_diff": 1, "clean": 1
}  # fmt: skip


def text(**changes: str) -> str:
    """Forty numbered lines, some replaced, so separate edits merge cleanly."""
    lines = [f"line {n}" for n in range(40)]
    for key, value in changes.items():
        lines[int(key[1:])] = value
    return "\n".join(lines) + "\n"


@pytest.fixture
def world(tmp_path):
    """Mainline and target branches covering every case the finder must handle."""
    k = Kernel(tmp_path / "linux")
    net = "net/{}.c".format
    shas = {}
    names = ("missing", "picked", "conflict", "reverted", "late", "same_patch", "same_subject")
    shas["bug"] = k.commit("net: add drivers", {net(n): text() for n in names})

    k.switch("chromeos-6.6", create=True)
    k.commit("CHROMIUM: net: local change", {net("conflict"): text(n5="local")}, "2024-01-05")

    k.switch("master")
    shas["new_bug"] = k.commit("net: add feature", {net("feature"): text()}, "2024-01-10")

    def fix(name: str, date: str, bug: str = "bug", file: str | None = None) -> None:
        message = f'net: fix {name}\n\nFixes: {shas[bug][:12]} ("bug")\nCc: stable@vger.kernel.org'
        shas[name] = k.commit(message, {net(file or name): text(n5=f"fixed {name}")}, date)

    fix("missing", "2024-02-01")
    fix("picked", "2024-02-02")
    fix("conflict", "2024-02-03")
    fix("absent_bug", "2024-02-04", bug="new_bug", file="feature")
    fix("reverted", "2024-02-05")
    k.commit(
        f"Revert it\n\nThis reverts commit {shas['reverted']}.",
        {net("reverted"): text()}, "2024-02-06",
    )  # fmt: skip
    fix("same_patch", "2024-02-07")
    fix("same_subject", "2024-02-08")
    k.commit("net: typo\n\nFixes: last week's bug", {net("typo"): "x\n"}, "2024-02-09")

    # Written before 1 March but merged into mainline after it.
    k.switch("topic", create=True)
    fix("late", "2024-02-15")
    k.switch("master")
    k.commit("unrelated", {"other.txt": "x"}, "2024-02-20")
    k.merge("topic", "2024-03-10")

    k.switch("chromeos-6.6")
    k.commit(
        f"UPSTREAM: net: fix picked\n\n(cherry picked from commit {shas['picked']})",
        {net("picked"): text(n5="fixed picked")}, "2024-02-20",
    )  # fmt: skip
    k.commit("other title", {net("same_patch"): text(n5="fixed same_patch")}, "2024-02-20")
    k.commit(
        "BACKPORT: net: fix same_subject",
        {net("same_subject"): text(n5="different fix")}, "2024-02-20",
    )  # fmt: skip
    shas["answer"] = k.commit(
        f"UPSTREAM: net: fix missing\n\n(cherry picked from commit {shas['missing']})",
        {net("missing"): text(n5="fixed missing")}, "2024-04-01",
    )  # fmt: skip

    k.switch("vulns", create=True)
    k.commit("CVE", {"cve/published/2024/CVE-2024-1.sha1": shas["missing"] + "\n"}, "2024-02-10")
    k.commit("CVE", {"cve/published/2024/CVE-2024-2.sha1": shas["conflict"] + "\n"}, "2024-03-20")

    def remote(name: str, branch: str) -> Remote:
        return Remote(name, k.path.as_uri(), branch)

    config = Config(
        data_dir=tmp_path / "data", min_free_gb=1, subsystem=["net"],
        target=remote("target", "chromeos-6.6"), source=remote("source", "master"),
        stable=remote("stable", "chromeos-6.6"), vulns=remote("vulns", "vulns"),
        weights=WEIGHTS,
    )  # fmt: skip
    return k, config, shas


MARCH = datetime(2024, 3, 1, tzinfo=UTC)


def decisions_by_subject(history: History, when: datetime) -> dict[str, finder.Decision]:
    view = history.target_view(history.target_at(when))
    found = finder.find(history, view, history.source_at(when))
    return {d.commit.subject.removeprefix("net: fix "): d for d in found}


def test_finder_decisions(world):
    _, config, _ = world
    fetch.fetch_all(config)
    found = decisions_by_subject(History(config), MARCH)

    assert {name for name, d in found.items() if d.kept} == {"missing", "conflict"}
    assert "message reference" in found["picked"].reason
    assert "same patch-id" in found["same_patch"].reason
    assert "same author and subject" in found["same_subject"].reason
    assert "not in the target" in found["absent_bug"].reason
    assert "later reverted" in found["reverted"].reason
    assert "malformed" in found["net: typo"].reason


def test_commit_written_before_but_merged_after_is_excluded(world):
    _, config, _ = world
    fetch.fetch_all(config)
    history = History(config)

    assert "late" not in decisions_by_subject(history, MARCH)
    assert decisions_by_subject(history, datetime(2024, 3, 20, tzinfo=UTC))["late"].kept


def test_cherry_pick_statuses(world):
    _, config, shas = world
    fetch.fetch_all(config)
    history = History(config)
    old, new = history.target_at(MARCH), history.target_tip

    assert tester.cherry_pick(history.repo, old, shas["missing"]).status == "clean"
    assert tester.cherry_pick(history.repo, new, shas["missing"]).status == "already_applied"
    assert tester.cherry_pick(history.repo, old, "0" * 40).status == "error"
    conflict = tester.cherry_pick(history.repo, old, shas["conflict"])
    assert conflict.status == "conflict"
    assert conflict.files == ["net/conflict.c"]
    assert "local" in conflict.hunks["net/conflict.c"]


def test_replay_scores_real_backport(world):
    _, config, shas = world
    fetch.fetch_all(config)
    record, fixes, _ = replay.replay_date(config, History(config), MARCH)

    assert [f["sha"] for f in record["fixes"] if f["backported"]] == [shas["missing"]]
    assert record["routes"] == {"individual_pick": 1, "stable_merge": 0}
    assert record["clean_prediction"] == {"checked": 1, "matched": 1}
    assert record["finder_recall"]["all_ages_any_commit"] == {"listed": 1, "total": 1}
    assert record["hits"]["random"]["10"] == 1
    by_sha = {f.commit.sha: f for f in fixes}
    assert by_sha[shas["missing"]].cve == "CVE-2024-1"
    assert by_sha[shas["conflict"]].cve is None  # published after the replay date


def test_replay_uses_nothing_from_after_the_date(world):
    """Deleting the future must not change the list the tool produces."""
    k, config, _ = world
    fetch.fetch_all(config)
    with_future, _, _ = replay.replay_date(config, History(config), MARCH)

    for branch in ("chromeos-6.6", "master", "vulns"):
        past = k.git("rev-list", "-1", "--first-parent", "--before=2024-03-01T00:00Z", branch)
        k.git("branch", "-f", f"past-{branch}", past)
    past_config = replace(
        config,
        data_dir=config.data_dir / "past",
        target=replace(config.target, branch="past-chromeos-6.6"),
        source=replace(config.source, branch="past-master"),
        vulns=replace(config.vulns, branch="past-vulns"),
    )
    fetch.fetch_all(past_config)
    without_future, _, _ = replay.replay_date(past_config, History(past_config), MARCH)

    def list_only(record):
        return [
            {k: v for k, v in f.items() if k not in ("backported", "route")}
            for f in record["fixes"]
        ]

    assert json.dumps(list_only(with_future)) == json.dumps(list_only(without_future))
    assert with_future["backported"] == 1
    assert without_future["backported"] == 0


def saved(date: str, *fixes: tuple[bool, bool]) -> dict:
    """fixes are (is a CVE, was backported) pairs."""
    names = list(WEIGHTS)
    items = [
        {
            "sha": str(i),
            "order": -i,
            "backported": hit,
            "signals": {n: n == "cve" and cve for n in names},
        }
        for i, (cve, hit) in enumerate(fixes)
    ]
    return {"date": date, "fixes": items}


def test_tuning_learns_the_useful_signal():
    train = [saved("2024-01-01", (False, False), (False, False), (True, True))]
    weights = replay.tune(train, WEIGHTS)
    assert weights["cve"] > 0
    assert replay.rank_saved(train[0]["fixes"], weights)[0]["backported"]


def test_later_dates_start_after_tuning_answers_are_known():
    dates = [saved(f"2024-{month:02}-01") for month in range(1, 13)]
    train, test = replay.split_dates(dates, answer_days=180)
    assert train[-1]["date"] == "2024-06-01"
    assert [d["date"] for d in test] == ["2024-12-01"]


def test_similarity_ignores_context_and_headers():
    ours = "--- a/x\n+++ b/x\n context\n-old\n+new\n"
    assert replay.similarity(ours, "-old\n+new\n other\n") == 1.0
    assert replay.similarity(ours, "-something\n+else\n") == 0.0

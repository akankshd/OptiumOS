import json
from dataclasses import replace

import pytest

from optiumos import fetch
from optiumos.gitrepo import GitError, run_git


def test_fetches_full_history_of_every_remote(config):
    record = fetch.fetch_all(config)

    assert set(record["branches"]) == {"target", "source", "stable", "vulns"}
    for branch in record["branches"].values():
        count = run_git("rev-list", "--count", branch["ref"], repo=config.repo_path)
        assert count == "2"
    assert record["used_fallback"] is False
    assert json.loads(config.fetch_record_path.read_text()) == record


def missing_objects(config, ref):
    output = run_git("rev-list", "--objects", "--missing=print", ref, repo=config.repo_path)
    return [line for line in output.splitlines() if line.startswith("?")]


def test_skips_file_contents_except_for_cve_data(config):
    fetch.fetch_all(config)

    assert len(missing_objects(config, config.source.ref)) == 2
    assert missing_objects(config, config.vulns.ref) == []


def test_can_run_twice(config):
    assert fetch.fetch_all(config)["branches"] == fetch.fetch_all(config)["branches"]


def test_unreachable_target_falls_back_to_stable_and_says_so(config, tmp_path):
    bad_url = (tmp_path / "nowhere").as_uri()
    config = replace(config, target=replace(config.target, url=bad_url))

    record = fetch.fetch_all(config)

    assert record["used_fallback"] is True
    assert "linux-6.6.y" in record["fallback_reason"]
    assert record["branches"]["target"]["sha"] == record["branches"]["stable"]["sha"]


def test_missing_target_branch_is_an_error_not_a_fallback(config):
    config = replace(config, target=replace(config.target, branch="chromeos-9.9"))

    with pytest.raises(GitError, match="chromeos-9.9 does not exist"):
        fetch.fetch_all(config)

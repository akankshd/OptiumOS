from dataclasses import replace

import pytest

from optiumos import cli, doctor, fetch


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("git version 2.50.1 (Apple Git-155)", (2, 50, 1)),
        ("v22.14.0", (22, 14, 0)),
        ("no numbers here", None),
    ],
)
def test_parse_version(text, expected):
    assert doctor.parse_version(text) == expected


def test_old_tool_fails():
    check = doctor.check_tool("git", (999, 0))
    assert check.label == "FAIL"
    assert "need 999.0+" in check.detail


def test_missing_tool_for_a_later_milestone_only_warns():
    check = doctor.check_tool("no-such-tool", needed_for="M6")
    assert check.label == "WARN"


def test_branch_check(config):
    assert doctor.check_branch(config.target).label == "OK"
    missing = replace(config.target, branch="chromeos-9.9")
    assert doctor.check_branch(missing).label == "FAIL"


def test_data_check_before_and_after_fetch(config):
    assert doctor.check_data(config).label == "WARN"
    fetch.fetch_all(config)
    assert doctor.check_data(config).label == "OK"


def test_doctor_exit_code(config):
    assert cli.run_doctor(config, None) == 0
    broken = replace(config, target=replace(config.target, branch="chromeos-9.9"))
    assert cli.run_doctor(broken, None) == 1

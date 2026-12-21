import pytest

from optiumos import parse

SHA = "0123456789abcdef0123456789abcdef01234567"


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (f'Fixes: {SHA[:12]} ("some bug")', [SHA[:12]]),
        (f"fixes: commit {SHA}", [SHA]),
        (f"Fixes: {SHA[:12]} (a)\nFixes: {SHA[:8]} (b)", [SHA[:12], SHA[:8]]),
        ("Fixes: the bug from last week", []),
        ("Fixes: https://bugzilla.kernel.org/1", []),
        ("This fixes: nothing", []),
    ],
)
def test_fixes(message, expected):
    assert parse.fixes(message) == expected


@pytest.mark.parametrize(
    "message",
    [
        f"(cherry picked from commit {SHA})",
        f"(cherry picked from commit {SHA}\n https://example.com/linux.git main)",
        f"(cherry-picked from commit {SHA})",
        f"(backported from commit {SHA})",
        f"commit {SHA} upstream.",
        f"[ Upstream commit {SHA} ]",
    ],
)
def test_upstream_references(message):
    assert parse.upstream_references(f"subject\n\n{message}\n\nbody") == [SHA]


def test_plain_mention_is_not_an_upstream_reference():
    assert parse.upstream_references(f"This follows commit {SHA}.") == []


@pytest.mark.parametrize(
    "subject",
    [
        "UPSTREAM: Bluetooth: fix it",
        "BACKPORT: FROMGIT: Bluetooth: fix it",
        "FROMLIST: Bluetooth: fix it",
        "CHROMIUM: Bluetooth: fix it",
        "Bluetooth: fix it",
    ],
)
def test_plain_subject(subject):
    assert parse.plain_subject(subject) == "bluetooth: fix it"


@pytest.mark.parametrize(
    "line",
    ["Cc: stable@vger.kernel.org", "CC: <stable@vger.kernel.org> # 6.1", "Cc: stable@kernel.org"],
)
def test_cc_stable(line):
    assert parse.CC_STABLE.search(f"subject\n\n{line}\n")


@pytest.mark.parametrize(
    "text",
    [
        "slab-use-after-free",
        "UAF",
        "buffer overflow",
        "out-of-bounds",
        "memory leak",
        "NULL pointer",
    ],
)
def test_serious_bug(text):
    assert parse.SERIOUS_BUG.search(text)


def test_ordinary_words_are_not_serious():
    assert not parse.SERIOUS_BUG.search("Fix typo in the release notes")

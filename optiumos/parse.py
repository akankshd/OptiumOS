"""Reads tags from kernel commit messages."""

import re

HASH = r"([0-9a-f]{7,40})\b"

FIXES = re.compile(rf"^\s*Fixes:\s*(?:commit\s+)?{HASH}", re.IGNORECASE | re.MULTILINE)
UPSTREAM_REFERENCES = [
    re.compile(rf"\((?:cherry[ -]picked|backported) from commit {HASH}", re.IGNORECASE),
    re.compile(rf"^\s*commit {HASH} upstream", re.IGNORECASE | re.MULTILINE),
    re.compile(rf"\[\s*Upstream commit {HASH}\s*\]", re.IGNORECASE),
]
REVERTS = re.compile(rf"This reverts commit {HASH}", re.IGNORECASE)
SUBJECT_PREFIX = re.compile(r"^(?:UPSTREAM|BACKPORT|FROMGIT|FROMLIST|CHROMIUM):\s*", re.IGNORECASE)

CC_STABLE = re.compile(r"^\s*Cc:.*\bstable@(?:vger\.)?kernel\.org", re.IGNORECASE | re.MULTILINE)
CRASH_REPORT = re.compile(
    r"^\s*Reported-(?:and-tested-)?by:.*syzbot|^\s*(?:Call Trace:|BUG: |Oops: )|KASAN: ",
    re.IGNORECASE | re.MULTILINE,
)
SERIOUS_BUG = re.compile(
    r"use[- ]after[- ]free|\bUAF\b|overflow|out[- ]of[- ]bounds|\bOOB\b|\bleak|deadlock"
    r"|null[- ](?:pointer|ptr)",
    re.IGNORECASE,
)


def fixes(message: str) -> list[str]:
    """Hashes named in Fixes: tags. Malformed tags are skipped."""
    return [h.lower() for h in FIXES.findall(message)]


def has_fixes_line(message: str) -> bool:
    return re.search(r"^\s*Fixes:", message, re.IGNORECASE | re.MULTILINE) is not None


def upstream_references(message: str) -> list[str]:
    """Hashes of the mainline commits this commit says it was copied from."""
    return [h.lower() for pattern in UPSTREAM_REFERENCES for h in pattern.findall(message)]


def reverts(message: str) -> list[str]:
    return [h.lower() for h in REVERTS.findall(message)]


def plain_subject(subject: str) -> str:
    """Remove ChromeOS prefixes such as 'BACKPORT: FROMGIT: '."""
    while match := SUBJECT_PREFIX.match(subject):
        subject = subject[match.end() :]
    return subject.strip().lower()

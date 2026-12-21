# OptiumOS

Finds bug fixes that an older ChromeOS kernel is missing, checks whether each one
can be copied over cleanly, and ranks them by urgency.

**Status:** milestone 0 (setup). Only `doctor` and `fetch` exist so far. There are no
results yet: not measured. See [plan.md](plan.md) for the full plan.

## Setup

Needs Python 3.11+, Git 2.40+ and about 40 GB of free disk space.

```
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

optiumos doctor    # check tools and that the kernel branches exist
optiumos fetch     # download kernel history into data/ (large, git-ignored)
```

Branches and URLs are set in [config/default.toml](config/default.toml). If the ChromeOS
server is unreachable, `fetch` uses the matching stable branch and records that in
`data/fetch.json`.

## Development

```
ruff check .
ruff format --check .
pytest
```

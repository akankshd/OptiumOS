# OptiumOS

Older ChromeOS kernels miss bug fixes that are already in mainline Linux. OptiumOS finds those
fixes, checks whether each one can be copied over cleanly, ranks them by urgency, and explains
the ones that conflict.

**[See the live report](https://akankshd.github.io/OptiumOS/)**

![The report, listing missing Bluetooth fixes by urgency](docs/screenshot.png)

## Try it in a minute

Needs Python 3.11+ and Git 2.40+. This uses a tiny made-up kernel, so nothing large is downloaded.

```
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
optiumos demo
```

To see the real results in a browser (needs Node 20+):

```
cd web
npm ci
npm run dev
```

## Results

Bluetooth code on `chromeos-6.6`, data fetched 2026-12-21. Every number comes from a file in
[results/](results).

**Now:** 265 fixes are missing. 167 merge cleanly and 98 conflict. The top 15 clean fixes all
compiled, and a kernel with all 15 applied booted in QEMU.

**Replay test:** the tool was rewound to 25 monthly dates (June 2024 to June 2026). Its lists were
compared with what reached the branch in the following 180 days.

| Order | Precision at 10 | Precision at 25 | Precision at 50 | Recall at 50 |
|---|---|---|---|---|
| **OptiumOS** | **79.7%** | **77.3%** | **76.3%** | **96.3%** |
| `Cc: stable` first | 73.1% | 74.9% | 75.5% | 95.2% |
| Newest first | 69.2% | 73.9% | 75.5% | 95.2% |
| Random | 72.5% | 74.6% | 75.8% | 95.6% |

| Finder recall, counting | Listed | Total | Recall |
|---|---|---|---|
| Every later backport | 375 | 860 | 43.6% |
| Those with a `Fixes:` tag | 375 | 558 | 67.2% |
| Those that reached mainline in the last 90 days | 375 | 536 | 70.0% |
| Last 90 days, with a `Fixes:` tag | 375 | 411 | 91.2% |

- When a fix merged cleanly, the result matched the engineer's version 329 of 344 times (95.6%).
- Weights tuned on the earlier dates scored 87.5% precision at 10 on the later dates, against
  86.3% for the original weights. The gain is small, so the original weights are still the default.

**AI explanations:** Gemini 3.5 Flash-Lite was given 15 real conflicts: 5 current ones, and 10 that
engineers later solved. No person has reviewed its answers.

| Fix date | Conflicts | Valid answers | Diffs that apply | AI similarity | Original fix similarity |
|---|---|---|---|---|---|
| Up to 2026-03-31 | 1 | 1 | 1 of 1 | 90.0% (1 compared) | 100.0% |
| After 2026-03-31 | 14 | 14 | 3 of 12 | 81.5% (8 compared) | 100.0% |

Similarity compares changed lines with the engineer's backport. The last column scores the original
fix copied without changes, and it wins. So the AI's patches are not reliable, and its
explanations still need checking. The model may have seen fixes from before its March 2026 training cutoff.

## What the numbers do not say

- **The ranking lead is modest.** Most listed fixes were backported eventually, so even random
  order scores well.
- **Nearly all backports came from bulk stable merges:** 372 of 375. Only 3 were individual picks,
  so this mostly measures what the stable maintainers accept, not what ChromeOS engineers chose.
- The same fix can count on several dates. The 375 backports are 181 different fixes.
- A fix that was never backported is not always a wrong answer, so precision is a lower bound.
- Engineers' choices are a proxy for importance, not perfect truth.
- Results from Bluetooth may not carry over to other subsystems.
- "Clean" means the text merged. It does not mean the fix is correct.
- The [20 checked decisions](docs/manual-check.md) are a first pass by an AI agent and still need
  human review.

## How it works

1. **Find.** List mainline commits with a `Fixes:` tag. Keep those whose bug is in the target
   branch and whose fix is not. A fix counts as present if a commit message refers to it, the
   patch-id matches, or the author and subject match.
2. **Test.** Simulate each cherry-pick with `git merge-tree`, without a working copy.
3. **Rank.** Add up points for a CVE, `Cc: stable`, a serious bug type, a crash report, a small
   diff and a clean merge. The weights are in [config/default.toml](config/default.toml).
4. **Explain.** Send conflicts to an LLM and check its answer. This step is optional.
5. **Replay.** Repeat steps 1 to 3 as of a past date and compare with what happened next. A test
   deletes everything after the date and confirms the list does not change.

## Run it on the real kernel

Needs about 40 GB of free disk space. The download is about 2.5 GB.

```
optiumos doctor
optiumos fetch
optiumos find
optiumos test <commit>
optiumos replay --from 2024-06-01 --to 2026-06-20
optiumos tune
```

To explain conflicts, put `GEMINI_API_KEY=...` in a `.env` file, which git ignores. Each run stops
at 20 conflicts or $5, whichever comes first.

```
optiumos conflicts --from 2024-06-01 --to 2026-06-20
optiumos explain
```

Gemini's free tier limits requests per day. Answers are cached, so running `explain` again only
repeats the ones that failed.

`optiumos summarize` writes a short plain-English summary of every missing fix.

The report also has an assistant that answers questions about the report or any mainline commit. It
runs as a small server function on a separate site, which keeps the API key private. The rest of
the report works without it.

If Python cannot verify certificates on macOS, set `SSL_CERT_FILE=/etc/ssl/cert.pem`.

The Analysis workflow in GitHub Actions runs everything except `explain`. The Build check workflow
compiles the clean fixes and boots a patched kernel. Mainline and stable come from GitHub mirrors,
because git.kernel.org does not support partial clones.

## Development

```
pip install -e ".[dev]"
ruff check .
ruff format --check .
pytest
```

The [demo script](docs/demo.md) is a 60-second walkthrough. The original plan is in
[plan.md](plan.md).

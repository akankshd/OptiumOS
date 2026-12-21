import json
from types import SimpleNamespace

import pytest
from test_find_and_replay import MARCH, world  # noqa: F401

from optiumos import analyze, explain_run, explainer, fetch, gitrepo
from optiumos.history import History

GOOD = {
    "why_it_conflicts": "The line differs.",
    "suggested_change": None,
    "prerequisites": [],
    "confidence": "low",
    "risks": "Check it.",
}


class FakeProvider:
    name = "fake"

    def __init__(self, answer: str):
        self.answer = answer
        self.prompts = []

    def max_cost(self, prompt):
        return 1.0

    def ask(self, prompt):
        self.prompts.append(prompt)
        return self.answer, 0.5


@pytest.fixture
def conflict(world):  # noqa: F811
    _, config, shas = world
    fetch.fetch_all(config)
    history = History(config)
    view = history.target_view(history.target_at(MARCH))
    fixes, _ = analyze.analyze(history, view, history.source_at(MARCH), {}, config.weights)
    config.llm.update(max_conflicts=5, max_dollars=5.0, training_cutoff="2024-01-31")
    fix = next(f for f in fixes if f.commit.sha == shas["conflict"])
    return config, explain_run.describe(history, view.sha, fix)


def explain(config, provider, conflict):
    engine = explainer.Explainer(config, provider)
    return engine, engine.explain(conflict["prompt"], conflict["target_files"])


def test_good_diff_is_checked_against_the_target(conflict):
    config, details = conflict
    diff = (
        "--- a/net/conflict.c\n+++ b/net/conflict.c\n@@ -5,3 +5,3 @@\n"
        " line 4\n-local\n+local fixed\n line 6\n"
    )
    provider = FakeProvider(json.dumps({**GOOD, "suggested_change": diff}))
    _, answer = explain(config, provider, details)

    assert answer["diff_applies"] is True
    assert answer["label"] == "AI suggestion, needs human review"
    assert "local" in provider.prompts[0]


def test_bad_diff_is_reported(conflict):
    config, details = conflict
    diff = "--- a/net/conflict.c\n+++ b/net/conflict.c\n@@ -1 +1 @@\n-nope\n+x\n"
    provider = FakeProvider(json.dumps({**GOOD, "suggested_change": diff}))
    _, answer = explain(config, provider, details)
    assert answer["diff_applies"] is False


def test_answers_are_cached(conflict):
    config, details = conflict
    provider = FakeProvider(json.dumps(GOOD))
    explain(config, provider, details)
    second, _ = explain(config, provider, details)
    assert len(provider.prompts) == 1
    assert second.dollars == 0


@pytest.mark.parametrize("limit", [{"max_conflicts": 0}, {"max_dollars": 0.9}])
def test_spending_caps_stop_before_the_request(conflict, limit):
    config, details = conflict
    config.llm.update(limit)
    provider = FakeProvider(json.dumps(GOOD))
    assert explain(config, provider, details)[1] is None
    assert provider.prompts == []


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "[]",
        json.dumps({**GOOD, "extra": 1}),
        json.dumps({**GOOD, "confidence": "certain"}),
        json.dumps({**GOOD, "prerequisites": ["; rm -rf /"]}),
    ],
)
def test_invalid_answers_are_rejected(text):
    with pytest.raises(explainer.ExplainerError):
        explainer.parse_answer(text)


def test_replayed_answers_are_compared_and_grouped(conflict):
    config, details = conflict
    provider = FakeProvider(json.dumps({**GOOD, "suggested_change": "-local\n+fixed\n"}))
    engine = explainer.Explainer(config, provider)
    solved = {
        **details,
        "kind": "replay",
        "engineer_diff": "-local\n+fixed\n",
        "original_similarity": 0.5,
    }
    records = explain_run.explain(engine, [solved])

    assert records[0]["similarity"] == 1.0
    assert "prompt" not in records[0]
    groups = explain_run.summarize(records, "2024-01-31")
    assert groups["after_training_cutoff"]["conflicts"] == 1
    assert groups["after_training_cutoff"]["mean_original_similarity"] == 0.5
    assert groups["before_training_cutoff"]["conflicts"] == 0


def test_raw_tabs_inside_the_diff_are_accepted():
    text = json.dumps({**GOOD, "suggested_change": "TAB"}).replace("TAB", "+\tfixed")
    assert explainer.parse_answer(text)["suggested_change"] == "+\tfixed"


def test_renamed_files_are_read_by_their_target_name(monkeypatch):
    target = {"old.c": "code"}

    def read(*args, **_):
        name = args[-1].split(":")[1]
        if name not in target:
            raise gitrepo.GitError("missing")
        return target[name]

    monkeypatch.setattr(gitrepo, "run_git", read)
    fix = SimpleNamespace(files=["new.c"], result=SimpleNamespace(files=["old.c"]))
    assert explainer.read_target_files(None, "tip", fix) == {"old.c": "code\n"}

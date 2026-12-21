import json

import pytest
from test_find_and_replay import MARCH, world  # noqa: F401

from optiumos import explainer, fetch, replay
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
    _, fixes, _ = replay.replay_date(config, history, MARCH)
    fix = next(f for f in fixes if f.commit.sha == shas["conflict"])
    config.llm.update(max_conflicts=5, max_dollars=5.0)
    return config, history.target_at(MARCH), fix


def test_good_diff_is_checked_against_the_target(conflict):
    config, target, fix = conflict
    diff = (
        "--- a/net/conflict.c\n+++ b/net/conflict.c\n@@ -5,3 +5,3 @@\n"
        " line 4\n-local\n+local fixed\n line 6\n"
    )
    provider = FakeProvider(json.dumps({**GOOD, "suggested_change": diff}))
    answer = explainer.Explainer(config, provider).explain(target, fix)

    assert answer["diff_applies"] is True
    assert answer["label"] == "AI suggestion, needs human review"
    assert "local" in provider.prompts[0]


def test_bad_diff_is_reported(conflict):
    config, target, fix = conflict
    diff = "--- a/net/conflict.c\n+++ b/net/conflict.c\n@@ -1 +1 @@\n-nope\n+x\n"
    provider = FakeProvider(json.dumps({**GOOD, "suggested_change": diff}))
    answer = explainer.Explainer(config, provider).explain(target, fix)
    assert answer["diff_applies"] is False


def test_answers_are_cached(conflict):
    config, target, fix = conflict
    provider = FakeProvider(json.dumps(GOOD))
    explainer.Explainer(config, provider).explain(target, fix)
    second = explainer.Explainer(config, provider)
    second.explain(target, fix)
    assert len(provider.prompts) == 1
    assert second.dollars == 0


@pytest.mark.parametrize("limit", [{"max_conflicts": 0}, {"max_dollars": 0.9}])
def test_spending_caps_stop_before_the_request(conflict, limit):
    config, target, fix = conflict
    config.llm.update(limit)
    provider = FakeProvider(json.dumps(GOOD))
    assert explainer.Explainer(config, provider).explain(target, fix) is None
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

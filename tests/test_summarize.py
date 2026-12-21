import json

from optiumos import summarize


class FakeProvider:
    name = "fake"
    calls = 0

    def ask(self, prompt):
        self.calls += 1
        good = {"what": "It crashed.", "risk": "It may crash."}
        return json.dumps({"aaa": good, "bbb": {"what": 1}, "unknown": good}), 0.0


def test_only_valid_requested_summaries_are_kept():
    fixes = [{"sha": sha, "message": "fix"} for sha in ("aaa", "bbb", "ccc")]
    earlier = {"ccc": {"what": "Done.", "risk": "None."}}
    provider = FakeProvider()

    result = summarize.summarize(provider, fixes, earlier)

    assert set(result) == {"aaa", "ccc"}
    assert provider.calls == 1

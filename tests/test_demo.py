from optiumos import cli


def test_demo_runs_and_is_labelled(capsys):
    assert cli.main(["demo"]) == 0
    output = capsys.readouterr().out
    assert "SAMPLE DATA" in output
    assert "1. score 7  clean     net: fix use-after-free in socket" in output
    assert "conflict  net: fix deadlock in pairing" in output
    assert "Skipped: net: fix timer" in output

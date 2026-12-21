from pathlib import Path

from optiumos import config


def test_default_config_loads():
    loaded = config.load(Path(__file__).parent.parent / "config" / "default.toml")

    assert loaded.target.branch == "chromeos-6.6"
    assert loaded.target.ref == "refs/remotes/target/chromeos-6.6"
    assert "net/bluetooth" in loaded.subsystem

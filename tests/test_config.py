import pytest

from mcbot.config import ConfigError, load


def env(tmp_path, **extra):
    base = {
        "DISCORD_BOT_TOKEN": "abc",
        "MC_CHANNEL_ID": "123",
        "MC_ALLOWED_USERS": "1, 2,3,",
        "MC_DIR": str(tmp_path),
    }
    base.update(extra)
    return base


def test_valid_config(tmp_path):
    c = load(env(tmp_path))
    assert c.channel_id == 123
    assert c.allowed_users == {1, 2, 3}
    assert c.service == "mc"
    assert c.start_timeout == 300


def test_optional_values(tmp_path):
    c = load(env(tmp_path, MC_SERVICE="paper", MC_START_TIMEOUT="120"))
    assert c.service == "paper"
    assert c.start_timeout == 120


def test_reports_every_problem_at_once(tmp_path):
    with pytest.raises(ConfigError) as e:
        load({"MC_CHANNEL_ID": "abc", "MC_ALLOWED_USERS": "", "MC_DIR": str(tmp_path / "nope")})
    msg = str(e.value)
    for trecho in ("DISCORD_BOT_TOKEN", "MC_CHANNEL_ID", "MC_ALLOWED_USERS", "MC_DIR"):
        assert trecho in msg


def test_rejects_non_numeric_user(tmp_path):
    with pytest.raises(ConfigError, match="MC_ALLOWED_USERS"):
        load(env(tmp_path, MC_ALLOWED_USERS="1,fulano"))


def test_rejects_bad_timeout(tmp_path):
    with pytest.raises(ConfigError, match="MC_START_TIMEOUT"):
        load(env(tmp_path, MC_START_TIMEOUT="5min"))

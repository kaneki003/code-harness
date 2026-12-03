import getpass

import pytest

from code_harness import cli, settings


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "HOME", tmp_path / "h")
    monkeypatch.setattr(settings, "CONFIG_FILE", tmp_path / "h" / "config.toml")
    settings.save_config("sk-original-key-1234", "https://api.example.com/v1", "old-model")
    return tmp_path


def test_set_model(home):
    cli.main(["config", "set", "model", "new-model"])
    assert settings.load_config()["model"] == "new-model"
    assert settings.load_config()["api_key"] == "sk-original-key-1234"


def test_set_base_url_validates(home):
    with pytest.raises(SystemExit):
        cli.main(["config", "set", "base-url", "ftp://nope"])
    cli.main(["config", "set", "base-url", "https://other.example/v1"])
    assert settings.load_config()["base_url"] == "https://other.example/v1"


def test_http_remote_url_warns(home, capsys):
    cli.main(["config", "set", "base-url", "http://remote.example/v1"])
    assert "unencrypted" in capsys.readouterr().out


def test_set_key_uses_hidden_prompt(home, monkeypatch):
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": "sk-brand-new-9999")
    cli.main(["config", "set", "api-key"])
    assert settings.load_config()["api_key"] == "sk-brand-new-9999"


def test_show_never_prints_full_key(home, capsys):
    cli.main(["config", "show"])
    out = capsys.readouterr().out
    assert "sk-original-key-1234" not in out
    assert "1234" in out and "old-model" in out


def test_unset_key(home):
    cli.main(["config", "unset", "api-key"])
    assert settings.load_config()["api_key"] == ""


def test_bad_usage_exits(home):
    with pytest.raises(SystemExit):
        cli.main(["config", "set"])
import os


def test_model_switch_is_live_and_saved(harness):
    main, ws = harness
    from code_harness import config, settings
    main._handle_slash("/model brand-new", [])
    assert config.MODEL == "brand-new"
    assert settings.load_config()["model"] == "brand-new"


def test_config_masks_key(harness, capsys):
    main, ws = harness
    main._handle_slash("/config", [])
    out = capsys.readouterr().out
    assert "sk-test-123456" not in out and "3456" in out


def test_key_change(harness, monkeypatch):
    main, ws = harness
    import getpass
    from code_harness import settings
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": "sk-fresh-key-7777")
    main._handle_slash("/key", [])
    assert os.environ["HARNESS_API_KEY"] == "sk-fresh-key-7777"
    assert settings.load_config()["api_key"] == "sk-fresh-key-7777"
import os


def test_stream_command(harness):
    main, ws = harness
    main._handle_slash("/stream off", [])
    assert os.environ["HARNESS_STREAM"] == "0"
    main._handle_slash("/stream on", [])
    assert os.environ["HARNESS_STREAM"] == "1"


def test_stream_command_bad_usage(harness, capsys):
    main, ws = harness
    main._handle_slash("/stream maybe", [])
    assert "Usage" in capsys.readouterr().out


def test_stream_enabled_default_on(monkeypatch):
    from code_harness.streaming import stream_enabled
    monkeypatch.delenv("HARNESS_STREAM", raising=False)
    assert stream_enabled()
    monkeypatch.setenv("HARNESS_STREAM", "0")
    assert not stream_enabled()

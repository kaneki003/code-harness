import json
from tests.fake import FakeClient, FakeMessage, tool_call

def test_trace_masks_tokens(harness, tmp_path, monkeypatch):
    main, ws = harness
    from code_harness import tracing
    f = tmp_path / "trace.jsonl"
    monkeypatch.setattr(tracing, "TRACE_FILE", str(f))
    tracing.log_event("x", text="key sk-abcdefghijklmnop and ghp_" + "a" * 30 + " Bearer abcdefghijklmnopqrstuv")
    line = f.read_text()
    assert "sk-abcdefgh" not in line and "ghp_aaaa" not in line and "abcdefghijklmnopqrstuv" not in line
    assert oct(f.stat().st_mode & 0o777) == "0o600"

def test_ctrl_c_is_logged_interrupted(harness, tmp_path, monkeypatch):
    main, ws = harness
    from code_harness import config, tracing
    f = tmp_path / "trace.jsonl"
    monkeypatch.setattr(tracing, "TRACE_FILE", str(f))
    class Boom(FakeClient):
        def _create(self, **r):
            if "tools" in r: raise KeyboardInterrupt
            return super()._create(**r)
    config.client = Boom([])
    import pytest
    with pytest.raises(KeyboardInterrupt):
        main.agent_loop([{"role": "user", "content": "hi"}])
    events = [json.loads(l) for l in f.read_text().splitlines()]
    assert [e for e in events if e["event"] == "run_end"][-1]["reason"] == "interrupted"

def test_edit_requires_unique_match(harness):
    main, ws = harness
    from code_harness.tools.edit import run_edit
    (ws / "a.txt").write_text("x x")
    assert "2 matches" in run_edit("a.txt", "x", "y")
    assert (ws / "a.txt").read_text() == "x x"

def test_file_tools_block_symlink_escape(harness, tmp_path):
    main, ws = harness
    from code_harness.tools.read import run_read
    from code_harness.tools.write import run_write
    from code_harness.tools.glob import run_glob
    secret = tmp_path / "secret.txt"; secret.write_text("TOPSECRET")
    (ws / "link").symlink_to(secret)
    assert "TOPSECRET" not in run_read("link")
    assert "escapes" in run_write("link", "overwritten")
    assert secret.read_text() == "TOPSECRET"
    assert "link" not in run_glob("*")
    assert "TOPSECRET" not in run_read("../secret.txt")

def test_slash_commands(harness, capsys):
    main, ws = harness
    h = [{"role": "user", "content": "x"}]
    main._handle_slash("/clear", h)
    assert h == []
    main._handle_slash("/nope", h)

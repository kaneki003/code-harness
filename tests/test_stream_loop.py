import json

from tests.fake_stream import FakeStreamClient, chunk, frag


def test_answer_is_streamed_once_and_saved(harness, monkeypatch, capsys):
    main, ws = harness
    from code_harness import config
    monkeypatch.setenv("HARNESS_STREAM", "1")
    config.client = FakeStreamClient([[chunk("Hel"), chunk("lo there")]])
    history = [{"role": "user", "content": "hi"}]
    main.agent_loop(history)
    out = capsys.readouterr().out
    assert out.count("Hello there") == 1
    assert history[-1] == {"role": "assistant", "content": "Hello there"}
    from code_harness import ui
    assert ui.last_stream_chars() == len("Hello there")


def test_streamed_tool_call_runs_and_history_is_valid(harness, monkeypatch):
    main, ws = harness
    from code_harness import config
    monkeypatch.setenv("HARNESS_STREAM", "1")
    args = json.dumps({"path": "hello.txt", "content": "hi"})
    config.client = FakeStreamClient([
        [chunk(tool_calls=[frag(0, id="c1", name="write", arguments=args[:10])]),
         chunk(tool_calls=[frag(0, arguments=args[10:])])],
        [chunk("done")],
    ])
    history = [{"role": "user", "content": "make hello.txt"}]
    main.agent_loop(history)
    assert (ws / "hello.txt").read_text() == "hi"
    roles = [m["role"] for m in history]
    assert roles == ["system", "user", "assistant", "tool", "assistant"]
    assert history[2]["tool_calls"][0]["id"] == history[3]["tool_call_id"] == "c1"


def test_streaming_off_uses_normal_calls(harness, monkeypatch):
    main, ws = harness
    from tests.fake import FakeClient, FakeMessage
    from code_harness import config
    monkeypatch.setenv("HARNESS_STREAM", "0")
    config.client = FakeClient([FakeMessage(content="plain")])
    history = [{"role": "user", "content": "hi"}]
    main.agent_loop(history)
    assert history[-1]["content"] == "plain"
    assert not any(r.get("stream") for r in config.client.requests)


def test_reasoning_streamed_once_and_never_saved(harness, monkeypatch, capsys):
    main, ws = harness
    from code_harness import config
    monkeypatch.setenv("HARNESS_STREAM", "1")
    monkeypatch.setenv("HARNESS_THINKING", "1")
    config.client = FakeStreamClient([[chunk(reasoning="pondering"), chunk("answer")]])
    history = [{"role": "user", "content": "q"}]
    main.agent_loop(history)
    assert capsys.readouterr().out.count("pondering") == 1
    assert "reasoning_content" not in history[-1]

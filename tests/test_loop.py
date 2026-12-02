from tests.fake import FakeClient, FakeMessage, tool_call

def test_write_then_answer(harness):
    main, ws = harness
    from code_harness import config
    config.client = FakeClient([
        FakeMessage(tool_calls=[tool_call("write", {"path": "hello.txt", "content": "hi"})]),
        FakeMessage(content="done"),
    ])
    history = [{"role": "user", "content": "make hello.txt"}]
    main.agent_loop(history)
    assert (ws / "hello.txt").read_text() == "hi"
    assert history[-1]["content"] == "done"
    assert history[0]["role"] == "system" and sum(m["role"] == "system" for m in history) == 1

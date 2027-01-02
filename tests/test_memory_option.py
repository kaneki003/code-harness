from tests.fake import FakeClient, FakeMessage


def test_no_helper_calls_by_default(harness, monkeypatch):
    main, ws = harness
    from code_harness import config
    monkeypatch.delenv("HARNESS_MEMORY", raising=False)
    config.client = FakeClient([FakeMessage(content="hi")])
    main.agent_loop([{"role": "user", "content": "hello"}])
    assert [r for r in config.client.requests if "tools" not in r] == []


def test_memory_on_makes_helper_calls(harness, monkeypatch):
    main, ws = harness
    from code_harness import config
    from code_harness.concurrency.memory_worker import wait_for_memory_jobs
    monkeypatch.setenv("HARNESS_MEMORY", "1")
    config.client = FakeClient([FakeMessage(content="hi")])
    main.agent_loop([{"role": "user", "content": "hello"}])
    wait_for_memory_jobs(timeout=3)
    # An empty registry needs no selection call before the first answer.
    assert ["tools" in r for r in config.client.requests] == [True, False]


def test_memory_toggle_is_live(harness, monkeypatch, capsys):
    main, _ = harness
    from code_harness import config
    from code_harness.concurrency.memory_worker import wait_for_memory_jobs
    from code_harness.memory.memory_registry import add_memories

    monkeypatch.setenv("HARNESS_MEMORY", "0")
    add_memories([{"name": "example", "description": "sample preference",
                   "type": "user", "content": "remember this"}])
    history = []
    main._handle_slash("/help", history)
    assert "/memory on|off" in capsys.readouterr().out

    for state in ("on", "off"):
        main._handle_slash(f"/memory {state}", history)
        main._handle_slash("/config", history)
        output = capsys.readouterr().out
        assert f"Memory {state}." in output and f"memory:    {state}" in output
        config.client = FakeClient([FakeMessage(content="hi")])
        history.append({"role": "user", "content": "hello"})
        main.agent_loop(history)
        wait_for_memory_jobs(timeout=3)
        helpers = [r for r in config.client.requests if "tools" not in r]
        assert bool(helpers) == (state == "on")
        request, = [r for r in config.client.requests if "tools" in r]
        tools = {t["function"]["name"] for t in request["tools"]}
        for tool in ("create_memory", "list_memories"):
            assert (tool in tools) == (state == "on")
        prompt = request["messages"][0]["content"]
        assert ("Persistent memory is enabled" if state == "on" else "/memory on") in prompt

    main._handle_slash("/memory", history)
    assert "example.md" in capsys.readouterr().out


def test_memory_invalid_usage_keeps_state(harness, monkeypatch, capsys):
    main, _ = harness
    monkeypatch.setenv("HARNESS_MEMORY", "1")
    for command in ("/memory maybe", "/memory off extra", "/memory clear extra"):
        main._handle_slash(command, [])
        assert "Usage: /memory" in capsys.readouterr().out
        assert main.memory_enabled()

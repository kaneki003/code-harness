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
    monkeypatch.setenv("HARNESS_MEMORY", "1")
    config.client = FakeClient([FakeMessage(content="hi")])
    main.agent_loop([{"role": "user", "content": "hello"}])
    assert [r for r in config.client.requests if "tools" not in r] != []
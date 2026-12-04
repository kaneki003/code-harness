import os

from tests.fake import FakeClient, FakeMessage


def test_model_change_applies_to_next_request(harness):
    main, ws = harness
    from code_harness import config
    config.client = FakeClient([FakeMessage(content="a"), FakeMessage(content="b")])
    main.agent_loop([{"role": "user", "content": "one"}])
    os.environ["HARNESS_MODEL"] = "second-model"
    main.agent_loop([{"role": "user", "content": "two"}])
    models = [r["model"] for r in config.client.requests if "tools" in r]
    assert models == ["m", "second-model"]


def test_client_is_rebuilt_when_key_changes(harness):
    main, ws = harness
    from code_harness import config
    first = config.get_client()
    assert config.get_client() is first
    os.environ["HARNESS_API_KEY"] = "sk-another-key-123456"
    assert config.get_client() is not first


def test_new_key_is_redacted_in_traces(harness):
    main, ws = harness
    from code_harness import tracing
    os.environ["HARNESS_API_KEY"] = "plainsecret-no-prefix"
    assert "plainsecret" not in tracing._redact("header plainsecret-no-prefix end")
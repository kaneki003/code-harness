from types import SimpleNamespace as NS

import pytest

from tests.fake import FakeClient, FakeMessage, tool_call
from tests.fake_server import completion_body
from tests.fake_stream import FakeStreamClient, chunk, frag


@pytest.fixture
def summary_history(harness, monkeypatch, tmp_path):
    from code_harness.context_management import summary_history

    monkeypatch.setattr(summary_history, "TRANSCRIPT_DIR", tmp_path / "transcripts")
    return summary_history


def long_history():
    return [
        {"role": "user", "content": "original task"},
        {"role": "assistant", "content": " old" * 77_000},
        {"role": "user", "content": "continue"},
    ]


def test_usage_is_per_request_and_excludes_reported_reasoning(harness, summary_history, monkeypatch):
    main, _ = harness
    from code_harness import config, llm

    monkeypatch.setenv("HARNESS_STREAM", "1")
    usage = NS(prompt_tokens=230_398, completion_tokens=101, total_tokens=230_499,
               completion_tokens_details=NS(reasoning_tokens=100))
    config.client = FakeStreamClient([
        [chunk("one"), chunk(empty=True, usage=usage)],
        [chunk("two"), chunk(empty=True, usage=usage)],
        [chunk("no usage")],
    ])
    history = long_history()
    for _ in range(3):
        main.agent_loop(history)
        history.append({"role": "user", "content": "next"})
    assert history[2]["content"] == " old" * 77_000
    assert llm.SESSION_TOKENS["total"] == 2 * usage.total_tokens


def test_stream_compacts_at_limit_and_preserves_pending_tool(harness, summary_history, monkeypatch):
    main, _ = harness
    from code_harness import config

    monkeypatch.setenv("HARNESS_STREAM", "1")
    config.client = FakeStreamClient([
        [chunk(tool_calls=[frag(0, "c1", "glob", '{"pattern":"*"}')]),
         chunk(empty=True, usage=NS(total_tokens=230_400))],
        [chunk("done"), chunk(empty=True, usage=NS(total_tokens=200))],
    ])
    history = long_history()
    main.agent_loop(history)
    assert history[0]["role"] == "system"
    assert history[1]["content"] == "original task"
    assert history[2]["content"].startswith("[Compacted]")
    assert history[3]["content"] == "continue"
    assert history[4]["tool_calls"][0]["id"] == history[5]["tool_call_id"] == "c1"
    assert history[-1]["content"] == "done"


@pytest.mark.parametrize("subagent", [False, True])
def test_nonstreaming_usage_without_total(harness, summary_history, monkeypatch, subagent):
    main, _ = harness
    from code_harness import config
    from code_harness.tools.subagent import spawn_subagent

    class Client(FakeClient):
        def _create(self, **request):
            response = super()._create(**request)
            if len(self.requests) == 1:
                response.usage = NS(prompt_tokens=230_390, completion_tokens=11)
            return response

    config.client = Client([
        FakeMessage(tool_calls=[tool_call("glob", {"pattern": "*"})]),
        FakeMessage("done"),
    ])
    events = []
    monkeypatch.setattr(summary_history, "log_event", lambda event, **kw: events.append(kw))
    if subagent:
        assert spawn_subagent("list files") == "done"
    else:
        main.agent_loop([{"role": "user", "content": "list files"}])
    assert [event["context_tokens"] for event in events] == [230_401]


def test_provider_overflow_compacts_and_retries_stream_once(harness, summary_history, monkeypatch):
    main, _ = harness
    from code_harness import config

    class Client(FakeStreamClient):
        attempts = 0

        def _create(self, **request):
            if request.get("stream"):
                self.attempts += 1
                if self.attempts == 1:
                    error = Exception("maximum context length exceeded")
                    error.status_code = 400
                    raise error
                assert request["messages"][2]["content"].startswith("[Compacted]")
            return super()._create(**request)

    monkeypatch.setenv("HARNESS_STREAM", "1")
    config.client = Client([[chunk("done")]])
    history = long_history()
    main.agent_loop(history)
    assert config.client.attempts == 2
    assert history[-1]["content"] == "done"


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("breakdown", [True, False])
def test_reasoning_stays_out_of_compaction_and_wire_requests(
    harness, summary_history, monkeypatch, stream, breakdown
):
    """Capture the SDK's serialized requests, including the history summary prompt."""
    import json
    import httpx
    from openai import OpenAI
    from code_harness import config

    main, _ = harness
    monkeypatch.setenv("HARNESS_STREAM", str(int(stream)))
    monkeypatch.setenv("HARNESS_THINKING", "1")
    requests = []
    usage = {"prompt_tokens": 230_398, "completion_tokens": 101, "total_tokens": 230_499}
    if breakdown:
        usage["completion_tokens_details"] = {"reasoning_tokens": 100}

    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        if "tools" not in body:
            content = "<think>PRIVATE_SUMMARY</think>public summary"
            counts = {"prompt_tokens": 8000, "completion_tokens": 10, "total_tokens": 8010}
        elif len(requests) == 1:
            content = "<think>PRIVATE_INLINE</think>public answer" + " x" * 77_000
            counts = usage
        else:
            content = "next answer"
            counts = {"prompt_tokens": 230_400, "completion_tokens": 1,
                      "total_tokens": 230_401} if len(requests) == 2 else usage
        message = {"role": "assistant", "content": content, "reasoning": "PRIVATE_FIELD"}
        content_type, data = completion_body(message, counts, body.get("stream"))
        return httpx.Response(200, content=data, headers={"Content-Type": content_type})

    history = []
    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        config.client = OpenAI(api_key="test", base_url="https://mock.invalid/v1", http_client=http)
        for query in ("start", "continue", "after compaction"):
            history.append({"role": "user", "content": query})
            main.agent_loop(history)
            if query == "start":
                assert not summary_history.TRANSCRIPT_DIR.exists()

    assert ["tools" in body for body in requests] == [True, True, False, True]
    assert "public answer" in requests[2]["messages"][0]["content"]
    assert "public summary" in json.dumps(requests[3]["messages"])
    assert "PRIVATE_" not in json.dumps(requests)
    assert "PRIVATE_" not in json.dumps(history)
    transcript, = summary_history.TRANSCRIPT_DIR.glob("*.jsonl")
    assert "PRIVATE_" not in transcript.read_text()


def test_unitemized_reasoning_uses_only_known_prompt_tokens(harness):
    from code_harness.llm import context_tokens
    from code_harness.streaming import assemble

    details = chunk()
    details.choices[0].delta.reasoning_details = [{"text": "private"}]
    thinking = chunk()
    thinking.choices[0].delta.thinking = "private"
    responses = [
        assemble([details, chunk("answer")]),
        assemble([thinking, chunk("answer")]),
        assemble([chunk("<thi"), chunk("nk>private</think>answer")]),
        NS(choices=[NS(message=FakeMessage([{"type": "thinking", "thinking": "private"}]))]),
    ]
    for response in responses:
        response.usage = {"total_tokens": 230_500}
        assert context_tokens(response) is None
        response.usage = {"prompt_tokens": 230_380, "total_tokens": 230_500}
        assert context_tokens(response) == 230_380
        response.usage = {"total_tokens": 230_500, "reasoning_tokens": 110}
        assert context_tokens(response) == 230_390
